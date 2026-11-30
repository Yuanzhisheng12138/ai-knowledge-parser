from __future__ import annotations

import re

from app.parsers.base import BaseParser, ParseContext
from app.parsers.utils import decode_text, page_meta
from app.schemas.models import Block, ParseResult

_PARAGRAPH_SPLIT_RE = re.compile(r"\n\s*\n")
_BULLET_RE = re.compile(r"^[-*+•·]\s+")
_ORDERED_RE = re.compile(r"^\d+[.)]\s+")


class TextParser(BaseParser):
    """纯文本解析器：按空行切分段落，识别简单列表。"""

    name = "text"
    extensions = ("txt",)

    def parse(self, context: ParseContext) -> ParseResult:
        text, warnings = decode_text(context.data)
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        blocks: list[Block] = []

        for raw_paragraph in _PARAGRAPH_SPLIT_RE.split(text):
            lines = [line.strip() for line in raw_paragraph.splitlines() if line.strip()]
            if not lines:
                continue

            if all(_BULLET_RE.match(line) or _ORDERED_RE.match(line) for line in lines):
                for line in lines:
                    ordered = bool(_ORDERED_RE.match(line))
                    item_text = _ORDERED_RE.sub("", line) if ordered else _BULLET_RE.sub("", line)
                    blocks.append(
                        Block(
                            type="list",
                            page=None,
                            text=item_text.strip(),
                            meta={"ordered": ordered, **page_meta(None)},
                        )
                    )
                continue

            blocks.append(
                Block(
                    type="paragraph",
                    page=None,
                    text="\n".join(lines),
                    meta=page_meta(None),
                )
            )

        if not blocks:
            warnings.append("文本文件没有可解析的内容")

        warnings.append("TXT 不包含页码信息，所有 block 的 page 为 null")
        document = self.build_document(context, page_count=None, warnings=warnings)
        return ParseResult(document=document, blocks=blocks)
