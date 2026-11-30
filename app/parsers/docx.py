from __future__ import annotations

import logging
import re
from io import BytesIO
from typing import Optional

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.errors import ParseError
from app.parsers.base import BaseParser, ParseContext
from app.parsers.utils import page_meta, stringify_cell
from app.schemas.models import Block, ParseResult, TableData

logger = logging.getLogger(__name__)

_HEADING_RE = re.compile(r"^(?:heading|标题)\s*([1-6])$", re.IGNORECASE)


def _heading_level(style_name: str) -> int:
    match = _HEADING_RE.match(style_name.strip())
    if match:
        return int(match.group(1))
    lowered = style_name.lower()
    if lowered == "title":
        return 1
    if lowered == "subtitle":
        return 2
    return 0


def _has_image(paragraph: Paragraph) -> bool:
    try:
        return bool(paragraph._p.xpath(".//a:blip"))
    except Exception:  # pragma: no cover - 取决于 lxml 命名空间实现
        return False


class DocxParser(BaseParser):
    """基于 python-docx 的 Word 解析器，保留标题层级与表格。"""

    name = "python-docx"
    extensions = ("docx",)

    def parse(self, context: ParseContext) -> ParseResult:
        try:
            document = Document(BytesIO(context.data))
        except Exception as exc:
            raise ParseError(f"DOCX 读取失败：{exc}") from exc

        blocks: list[Block] = []
        warnings = ["DOCX 不包含可靠页码信息，所有 block 的 page 为 null"]
        tables_seen = 0

        for child in document.element.body.iterchildren():
            if child.tag == qn("w:p"):
                block = self._paragraph_block(Paragraph(child, document), warnings)
                if block is not None:
                    blocks.append(block)
            elif child.tag == qn("w:tbl"):
                table = Table(child, document)
                rows = [
                    [stringify_cell(cell.text) for cell in row.cells] for row in table.rows
                ]
                rows = [row for row in rows if any(cell for cell in row)]
                if rows:
                    tables_seen += 1
                    blocks.append(
                        Block(
                            type="table",
                            page=None,
                            text="",
                            table=TableData(rows=rows),
                            meta={"table_index": tables_seen, **page_meta(None)},
                        )
                    )

        if not blocks:
            warnings.append("DOCX 未解析到任何内容块")

        document_meta = self.build_document(context, page_count=None, warnings=warnings)
        return ParseResult(document=document_meta, blocks=blocks)

    def _paragraph_block(
        self, paragraph: Paragraph, warnings: list[str]
    ) -> Optional[Block]:
        style_name = paragraph.style.name if paragraph.style is not None else ""
        text = paragraph.text.strip()

        if _has_image(paragraph):
            caption = text
            meta = {"caption": caption, **page_meta(None)}
            return Block(type="image", page=None, text=caption, meta=meta)

        if not text:
            return None

        level = _heading_level(style_name)
        if level:
            return Block(
                type="heading",
                level=level,
                page=None,
                text=text,
                meta={"style": style_name, **page_meta(None)},
            )

        lowered_style = style_name.lower()
        if "list" in lowered_style or "列表" in style_name:
            return Block(
                type="list",
                page=None,
                text=text,
                meta={
                    "style": style_name,
                    "ordered": "number" in lowered_style or "编号" in style_name,
                    **page_meta(None),
                },
            )

        return Block(
            type="paragraph",
            page=None,
            text=text,
            meta={"style": style_name, **page_meta(None)},
        )
