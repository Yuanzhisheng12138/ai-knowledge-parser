from __future__ import annotations

import logging
import re
from io import BytesIO
from typing import Optional

from pypdf import PdfReader

from app.errors import ParseError
from app.parsers.base import BaseParser, ParseContext
from app.parsers.utils import stringify_cell
from app.schemas.models import Block, ParseResult, TableData

logger = logging.getLogger(__name__)

_CHAPTER_RE = re.compile(r"^第[0-9一二三四五六七八九十百千零两]+[章节篇部]")
_NUMBERED_RE = re.compile(r"^([0-9]+(?:\.[0-9]+){0,5})[.、]?\s+\S")
_BULLET_RE = re.compile(r"^(?:[-*+•·]|\d+[.)])\s+")
_ORDERED_RE = re.compile(r"^\d+[.)]\s+")


def _heading_level(line: str) -> Optional[int]:
    if _CHAPTER_RE.match(line):
        return 1
    match = _NUMBERED_RE.match(line)
    if match:
        return min(match.group(1).count(".") + 1, 6)
    return None


def _blocks_for_page(text: str, page: int) -> list[Block]:
    blocks: list[Block] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            blocks.append(
                Block(type="paragraph", page=page, text="\n".join(buffer), meta={})
            )
            buffer.clear()

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            flush()
            continue
        level = _heading_level(line)
        if level is not None:
            flush()
            blocks.append(Block(type="heading", level=level, page=page, text=line, meta={}))
            continue
        if _BULLET_RE.match(line):
            flush()
            ordered = bool(_ORDERED_RE.match(line))
            blocks.append(
                Block(
                    type="list",
                    page=page,
                    text=_BULLET_RE.sub("", line).strip(),
                    meta={"ordered": ordered},
                )
            )
            continue
        buffer.append(line)
    flush()
    return blocks


def _extract_tables(
    data: bytes, page_count: int
) -> tuple[dict[int, list[list[list[str]]]], list[str]]:
    """使用可选的 pdfplumber 抽取表格；未安装或失败时返回 warning。"""

    try:
        import pdfplumber
    except Exception:
        return {}, ["未安装 pdfplumber，已跳过 PDF 表格抽取（可安装可选依赖 .[pdf]）"]

    tables: dict[int, list[list[list[str]]]] = {}
    try:
        with pdfplumber.open(BytesIO(data)) as pdf:
            for page_number, page in enumerate(pdf.pages[:page_count], start=1):
                for raw_table in page.extract_tables() or []:
                    rows = [
                        [stringify_cell(cell) for cell in row]
                        for row in raw_table
                        if row is not None
                    ]
                    rows = [row for row in rows if any(cell for cell in row)]
                    if rows:
                        tables.setdefault(page_number, []).append(rows)
    except Exception as exc:  # pdfplumber 对畸形 PDF 可能抛出多种异常
        logger.warning("pdf table extraction failed: %s", exc)
        return {}, [f"PDF 表格抽取失败，已跳过：{exc}"]
    return tables, []


class PdfParser(BaseParser):
    """基于 pypdf 的 PDF 解析器，按页保留文本与启发式标题层级。"""

    name = "pypdf"
    extensions = ("pdf",)

    def parse(self, context: ParseContext) -> ParseResult:
        try:
            reader = PdfReader(BytesIO(context.data))
            if reader.is_encrypted:
                try:
                    reader.decrypt("")
                except Exception as exc:
                    raise ParseError("PDF 已加密，无法解析") from exc
            page_count = len(reader.pages)
        except ParseError:
            raise
        except Exception as exc:
            raise ParseError(f"PDF 读取失败：{exc}") from exc

        tables, table_warnings = _extract_tables(context.data, page_count)
        warnings: list[str] = list(table_warnings)
        blocks: list[Block] = []
        empty_pages = 0

        for page_number, page in enumerate(reader.pages, start=1):
            try:
                page_text = page.extract_text() or ""
            except Exception as exc:
                warnings.append(f"第 {page_number} 页文本抽取失败：{exc}")
                page_text = ""
            if not page_text.strip():
                empty_pages += 1

            page_blocks = _blocks_for_page(page_text, page_number)
            if not page_blocks:
                page_blocks = [
                    Block(
                        type="paragraph",
                        page=page_number,
                        text="",
                        meta={"page_available": True, "empty_page": True},
                    )
                ]
            blocks.extend(page_blocks)

            for rows in tables.get(page_number, []):
                blocks.append(
                    Block(
                        type="table",
                        page=page_number,
                        text="",
                        table=TableData(rows=rows),
                        meta={"source": "pdfplumber"},
                    )
                )

        if page_count and empty_pages == page_count:
            warnings.append(
                "PDF 未提取到文本，可能是扫描件；如需 OCR / 版面理解请启用 docling"
            )

        document = self.build_document(context, page_count=page_count, warnings=warnings)
        return ParseResult(document=document, blocks=blocks)
