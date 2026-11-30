from __future__ import annotations

import asyncio
import logging
from pathlib import PurePath

from fastapi import APIRouter, File, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.errors import (
    EmptyFileError,
    FileTooLargeError,
    ParseTimeoutError,
    UnsupportedFileTypeError,
)
from app.parsers import parse_document
from app.parsers.base import extract_extension
from app.schemas.models import HealthResponse, ParseResult

router = APIRouter(prefix="/api/v1", tags=["parser"])
logger = logging.getLogger(__name__)

_CHUNK_SIZE = 1024 * 1024


def _settings(request: Request) -> Settings:
    return request.app.state.settings


async def _read_limited(upload: UploadFile, limit_bytes: int) -> bytes:
    """分块读取上传内容，超过限制立即中止，避免把超大文件读入内存。"""

    buffer = bytearray()
    while True:
        chunk = await upload.read(_CHUNK_SIZE)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > limit_bytes:
            raise FileTooLargeError(
                f"文件大小超过限制 {limit_bytes // (1024 * 1024)} MB"
            )
    if not buffer:
        raise EmptyFileError("上传文件为空")
    return bytes(buffer)


@router.get("/health", response_model=HealthResponse, summary="健康检查")
async def health() -> HealthResponse:
    return HealthResponse()


@router.post(
    "/parse",
    response_model=ParseResult,
    summary="解析文档并返回统一结构化结果",
    responses={
        400: {"description": "文件为空或请求不合法"},
        413: {"description": "文件超过大小限制"},
        415: {"description": "不支持的文件类型"},
        422: {"description": "文档解析失败"},
        504: {"description": "解析超时"},
    },
)
async def parse(
    request: Request, file: UploadFile = File(..., description="待解析文件")
) -> ParseResult:
    settings = _settings(request)
    filename = PurePath(file.filename or "").name

    if not filename:
        raise UnsupportedFileTypeError("缺少文件名，无法判断文件类型")

    extension = extract_extension(filename)
    if not extension:
        raise UnsupportedFileTypeError("文件缺少扩展名，无法判断文件类型")

    if extension not in settings.allowed_extension_set:
        raise UnsupportedFileTypeError(f"不支持的文件类型：.{extension}")

    try:
        data = await _read_limited(file, settings.max_file_size_bytes)
    finally:
        await file.close()

    try:
        result = await asyncio.wait_for(
            run_in_threadpool(parse_document, filename, data, settings),
            timeout=settings.parse_timeout_seconds,
        )
    except asyncio.TimeoutError as exc:
        logger.error(
            "parse timeout",
            extra={"document_filename": filename, "file_type": extension, "size_bytes": len(data)},
        )
        raise ParseTimeoutError(
            f"解析超时（>{settings.parse_timeout_seconds:g}s）：{filename}"
        ) from exc

    logger.info(
        "parse completed",
        extra={
            "document_filename": filename,
            "file_type": extension,
            "size_bytes": len(data),
            "parser": result.document.parser,
            "block_count": len(result.blocks),
            "warning_count": len(result.document.warnings),
        },
    )
    return result
