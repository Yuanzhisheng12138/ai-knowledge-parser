"""解析器入口：校验输入并按扩展名分发，支持 docling 可选加速/增强。"""

from __future__ import annotations

import logging
from pathlib import PurePath

from app.config import Settings
from app.errors import EmptyFileError, FileTooLargeError, UnsupportedFileTypeError
from app.parsers.base import ParseContext, ParserRegistry, build_default_registry, extract_extension
from app.parsers.docling_adapter import DOCLING_EXTENSIONS, DoclingError, parse_with_docling
from app.schemas.models import ParseResult

logger = logging.getLogger(__name__)

_registry: ParserRegistry = build_default_registry()


def supported_extensions() -> tuple[str, ...]:
    return _registry.supported_extensions


def parse_document(filename: str, data: bytes, settings: Settings) -> ParseResult:
    """校验并解析文档，返回契约定义的 ``ParseResult``。"""

    safe_name = PurePath(filename or "").name
    if not safe_name:
        raise UnsupportedFileTypeError("缺少文件名，无法判断文件类型")

    extension = extract_extension(safe_name)
    if not extension:
        raise UnsupportedFileTypeError("文件缺少扩展名，无法判断文件类型")

    if extension not in settings.allowed_extension_set:
        raise UnsupportedFileTypeError(
            f"不支持的文件类型：.{extension}；允许的类型："
            f"{', '.join(sorted(settings.allowed_extension_set))}"
        )

    if not data:
        raise EmptyFileError("上传文件为空")

    if len(data) > settings.max_file_size_bytes:
        raise FileTooLargeError(
            f"文件大小 {len(data)} 字节超过限制 {settings.max_file_size_bytes} 字节"
        )

    parser = _registry.get(extension)
    if parser is None:
        raise UnsupportedFileTypeError(f"暂未实现 .{extension} 的解析器")

    context = ParseContext(filename=safe_name, file_type=extension, data=data)

    if settings.enable_docling and extension in DOCLING_EXTENSIONS:
        try:
            return parse_with_docling(context, settings)
        except DoclingError as exc:
            logger.warning(
                "docling failed, falling back to %s: %s", parser.name, exc,
                extra={"document_filename": safe_name, "file_type": extension},
            )
            result = parser.parse(context)
            result.document.warnings.append(
                f"docling 解析失败，已回退到基础解析器（{parser.name}）：{exc}"
            )
            return result

    return parser.parse(context)
