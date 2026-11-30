from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Optional

from app.config import Settings
from app.parsers.base import ParseContext
from app.parsers.utils import page_meta, stringify_cell
from app.schemas.models import Block, ParsedDocument, ParseResult, TableData

logger = logging.getLogger(__name__)

# docling 能处理且本项目允许上传的扩展名。
DOCLING_EXTENSIONS = frozenset({"pdf", "docx", "xlsx", "xlsm", "md", "markdown"})


class DoclingError(Exception):
    """docling 调用失败；调用方应回退到基础解析器。"""


def _label(item: object) -> str:
    label = getattr(item, "label", "")
    return str(getattr(label, "value", label)).lower()


def _item_page(item: object) -> Optional[int]:
    provenance = getattr(item, "prov", None) or []
    if provenance:
        page_number = getattr(provenance[0], "page_no", None)
        if isinstance(page_number, int) and page_number > 0:
            return page_number
    return None


def _heading_level(item: object) -> int:
    label = _label(item)
    raw_level = getattr(item, "level", None)
    if isinstance(raw_level, int) and 1 <= raw_level <= 6:
        return raw_level
    if "title" in label:
        return 1
    return 2


def _table_rows(item: object) -> list[list[str]]:
    data = getattr(item, "data", None)
    grid = getattr(data, "grid", None) or []
    rows: list[list[str]] = []
    for row in grid:
        cells = [stringify_cell(getattr(cell, "text", "")) for cell in (row or [])]
        if any(cells):
            rows.append(cells)
    return rows


def _caption(item: object) -> str:
    text = (getattr(item, "text", "") or "").strip()
    if text:
        return text
    parts: list[str] = []
    for caption in getattr(item, "captions", None) or []:
        caption_text = (getattr(caption, "text", "") or "").strip()
        if caption_text:
            parts.append(caption_text)
    return " ".join(parts)


def _blocks_from_docling(document: object, warnings: list[str]) -> list[Block]:
    blocks: list[Block] = []

    for item, _ in document.iterate_items():  # type: ignore[attr-defined]
        label = _label(item)
        text = (getattr(item, "text", "") or "").strip()
        page = _item_page(item)
        meta = page_meta(page)

        if "table" in label:
            rows = _table_rows(item)
            if rows:
                blocks.append(
                    Block(
                        type="table",
                        page=page,
                        text="",
                        table=TableData(rows=rows),
                        meta={"source": "docling", **meta},
                    )
                )
            continue

        if "picture" in label or "image" in label:
            caption = _caption(item)
            blocks.append(
                Block(
                    type="image",
                    page=page,
                    text=caption,
                    meta={"caption": caption, "source": "docling", **meta},
                )
            )
            continue

        if not text:
            continue

        if "title" in label or "header" in label or "heading" in label:
            blocks.append(
                Block(
                    type="heading",
                    level=_heading_level(item),
                    page=page,
                    text=text,
                    meta={"source": "docling", **meta},
                )
            )
        elif "list" in label:
            blocks.append(
                Block(
                    type="list",
                    page=page,
                    text=text,
                    meta={"source": "docling", **meta},
                )
            )
        else:
            blocks.append(
                Block(
                    type="paragraph",
                    page=page,
                    text=text,
                    meta={"source": "docling", **meta},
                )
            )

    if not blocks:
        warnings.append("docling 未返回任何内容块")
    return blocks


def _page_count(document: object, blocks: list[Block]) -> Optional[int]:
    num_pages = getattr(document, "num_pages", None)
    if callable(num_pages):
        try:
            value = int(num_pages())
            if value > 0:
                return value
        except Exception:  # pragma: no cover - 取决于 docling 版本
            logger.debug("docling num_pages() failed", exc_info=True)
    pages = [block.page for block in blocks if block.page]
    return max(pages) if pages else None


def parse_with_docling(context: ParseContext, settings: Settings) -> ParseResult:
    """调用 docling 解析；任何失败都抛出 ``DoclingError`` 由上层回退。"""

    try:
        from docling.document_converter import DocumentConverter
    except Exception as exc:
        raise DoclingError(f"docling 未安装或导入失败：{exc}") from exc

    temp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            suffix=f".{context.file_type}",
            dir=str(settings.temp_dir_path),
            delete=False,
        ) as handle:
            handle.write(context.data)
            temp_path = Path(handle.name)

        result = DocumentConverter().convert(str(temp_path))
        document = result.document
        warnings: list[str] = []
        blocks = _blocks_from_docling(document, warnings)
        document_meta = ParsedDocument(
            filename=context.filename,
            file_type=context.file_type,
            page_count=_page_count(document, blocks),
            size_bytes=context.size_bytes,
            parser="docling",
            warnings=warnings,
        )
        return ParseResult(document=document_meta, blocks=blocks)
    except DoclingError:
        raise
    except Exception as exc:
        raise DoclingError(f"docling 解析失败：{exc}") from exc
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:  # pragma: no cover - 清理失败不应影响结果
                logger.warning("failed to remove temp file %s", temp_path)
