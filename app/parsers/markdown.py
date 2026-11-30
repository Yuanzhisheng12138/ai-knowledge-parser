from __future__ import annotations

from typing import Any, Optional

from markdown_it import MarkdownIt
from markdown_it.token import Token

from app.parsers.base import BaseParser, ParseContext
from app.parsers.utils import decode_text, page_meta
from app.schemas.models import Block, ParseResult, TableData


def _inline_text(token: Optional[Token]) -> str:
    if token is None:
        return ""
    children = token.children or []
    if not children:
        return token.content.strip()

    parts: list[str] = []
    for child in children:
        if child.type in ("text", "code_inline"):
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append(" ")
        elif child.type == "image":
            alt = child.content or child.attrGet("alt") or ""
            parts.append(str(alt))
    return "".join(parts).strip()


def _parse_list(tokens: list[Token], start: int) -> tuple[list[Block], int]:
    collected: list[dict[str, Any]] = []
    list_depth = 0
    ordered_stack: list[bool] = []
    item_stack: list[dict[str, Any]] = []
    index = start

    while index < len(tokens):
        token = tokens[index]
        token_type = token.type

        if token_type.endswith("_list_open"):
            list_depth += 1
            ordered_stack.append(token_type == "ordered_list_open")
        elif token_type.endswith("_list_close"):
            list_depth -= 1
            if ordered_stack:
                ordered_stack.pop()
            if list_depth == 0:
                index += 1
                break
        elif token_type == "list_item_open":
            item = {
                "depth": max(list_depth, 1),
                "ordered": ordered_stack[-1] if ordered_stack else False,
                "parts": [],
            }
            item_stack.append(item)
            collected.append(item)
        elif token_type == "list_item_close":
            if item_stack:
                item_stack.pop()
        elif token_type == "inline" and item_stack:
            text = _inline_text(token)
            if text:
                item_stack[-1]["parts"].append(text)
        index += 1

    blocks: list[Block] = []
    for item in collected:
        text = " ".join(part for part in item["parts"] if part).strip()
        if not text:
            continue
        blocks.append(
            Block(
                type="list",
                page=None,
                text=text,
                meta={
                    "list_depth": item["depth"],
                    "ordered": item["ordered"],
                    **page_meta(None),
                },
            )
        )

    return blocks, index


def _parse_table(tokens: list[Token], start: int) -> tuple[list[Block], int]:
    rows: list[list[str]] = []
    current_row: Optional[list[str]] = None
    pending_cell = False
    index = start + 1

    while index < len(tokens):
        token = tokens[index]
        if token.type == "table_close":
            index += 1
            break
        if token.type == "tr_open":
            current_row = []
        elif token.type == "tr_close":
            if current_row is not None:
                rows.append(current_row)
            current_row = None
        elif token.type in ("th_open", "td_open"):
            pending_cell = True
        elif token.type == "inline" and pending_cell:
            if current_row is None:
                current_row = []
            current_row.append(_inline_text(token))
            pending_cell = False
        index += 1

    if not any(any(cell for cell in row) for row in rows):
        return [], index

    block = Block(
        type="table",
        page=None,
        text="",
        table=TableData(rows=rows),
        meta={"source": "markdown", **page_meta(None)},
    )
    return [block], index


class MarkdownParser(BaseParser):
    """基于 markdown-it-py 的 Markdown 解析器，保留标题层级、列表与表格。"""

    name = "markdown-it"
    extensions = ("md", "markdown")

    def __init__(self) -> None:
        self._md = MarkdownIt("commonmark").enable("table")

    def parse(self, context: ParseContext) -> ParseResult:
        text, decode_warnings = decode_text(context.data)
        tokens = self._md.parse(text)
        blocks: list[Block] = []
        index = 0

        while index < len(tokens):
            token = tokens[index]

            if token.type == "heading_open":
                level_text = token.tag[1:] if token.tag.startswith("h") else ""
                level = int(level_text) if level_text.isdigit() else 1
                inline = tokens[index + 1] if index + 1 < len(tokens) else None
                heading_text = _inline_text(inline)
                if heading_text:
                    blocks.append(
                        Block(
                            type="heading",
                            level=min(max(level, 1), 6),
                            page=None,
                            text=heading_text,
                            meta=page_meta(None),
                        )
                    )
                index += 3
                continue

            if token.type == "paragraph_open":
                inline = tokens[index + 1] if index + 1 < len(tokens) else None
                if inline is not None:
                    children = inline.children or []
                    images = [child for child in children if child.type == "image"]
                    only_images = images and all(
                        child.type in ("image", "softbreak", "hardbreak") for child in children
                    )
                    if only_images:
                        for image in images:
                            alt = image.content or ""
                            blocks.append(
                                Block(
                                    type="image",
                                    page=None,
                                    text=alt,
                                    meta={
                                        "caption": alt,
                                        "src": image.attrGet("src") or "",
                                        **page_meta(None),
                                    },
                                )
                            )
                    else:
                        paragraph_text = _inline_text(inline)
                        if paragraph_text:
                            blocks.append(
                                Block(
                                    type="paragraph",
                                    page=None,
                                    text=paragraph_text,
                                    meta=page_meta(None),
                                )
                            )
                index += 3
                continue

            if token.type in ("bullet_list_open", "ordered_list_open"):
                list_blocks, index = _parse_list(tokens, index)
                blocks.extend(list_blocks)
                continue

            if token.type == "table_open":
                table_blocks, index = _parse_table(tokens, index)
                blocks.extend(table_blocks)
                continue

            index += 1

        warnings = list(decode_warnings)
        warnings.append("Markdown 不包含页码信息，所有 block 的 page 为 null")
        document = self.build_document(context, page_count=None, warnings=warnings)
        return ParseResult(document=document, blocks=blocks)
