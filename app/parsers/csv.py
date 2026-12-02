from __future__ import annotations

import csv
import logging
from io import StringIO
from pathlib import PurePath

from app.errors import ParseError
from app.parsers.base import BaseParser, ParseContext
from app.parsers.utils import decode_text, page_meta
from app.schemas.models import Block, ParseResult, TableData

logger = logging.getLogger(__name__)

# 表格类数据不做无限展开：超过资源上限时明确报错，
# 避免超大导出文件把解析与向量化拖垮。
MAX_ROWS = 100_000
MAX_COLUMNS = 256
SNIFF_BYTES = 8192


class CsvParser(BaseParser):
    """基于标准库 csv 的解析器：完整读取文件，输出 heading + 带列名的 table。"""

    name = "csv"
    extensions = ("csv", "tsv")

    def parse(self, context: ParseContext) -> ParseResult:
        text, warnings = decode_text(context.data)
        if not text.strip():
            raise ParseError("CSV 文件没有可解析的内容")

        delimiter = self._detect_delimiter(text, context.filename, warnings)
        rows = self._read_rows(text, delimiter, warnings)

        blocks: list[Block] = []
        title = PurePath(context.filename).stem or "CSV"
        blocks.append(
            Block(
                type="heading",
                level=1,
                page=None,
                text=title,
                meta={"sheet": title, **page_meta(None)},
            )
        )

        if rows:
            width = max(len(row) for row in rows)
            if width == 0:
                warnings.append("CSV 没有可用的列")
            else:
                rows = [row + [""] * (width - len(row)) for row in rows]
                blocks.append(
                    Block(
                        type="table",
                        page=None,
                        text="",
                        table=TableData(rows=rows),
                        meta={
                            "sheet": title,
                            "delimiter": delimiter,
                            "truncated": False,
                            "header_row": True,
                            **page_meta(None),
                        },
                    )
                )
        else:
            warnings.append("CSV 没有数据行")

        document = self.build_document(
            context,
            page_count=None,
            warnings=["CSV 不包含页码信息，所有 block 的 page 为 null", *warnings],
        )
        return ParseResult(document=document, blocks=blocks)

    def _detect_delimiter(self, text: str, filename: str, warnings: list[str]) -> str:
        """优先按扩展名（.tsv）判断，其次用 csv.Sniffer 猜测，最后回退逗号。"""

        if PurePath(filename).suffix.lower() == ".tsv":
            return "\t"
        sample = text[:SNIFF_BYTES]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            return dialect.delimiter
        except csv.Error:
            warnings.append("无法可靠识别分隔符，已按逗号解析")
            return ","

    def _read_rows(self, text: str, delimiter: str, warnings: list[str]) -> list[list[str]]:
        reader = csv.reader(StringIO(text), delimiter=delimiter)
        rows: list[list[str]] = []

        try:
            for row in reader:
                if not any(cell.strip() for cell in row):
                    continue
                if len(row) > MAX_COLUMNS:
                    raise ParseError(f"CSV columns exceed {MAX_COLUMNS}; split the file")
                rows.append([cell.strip() for cell in row])
                if len(rows) > MAX_ROWS:
                    raise ParseError(f"CSV rows exceed {MAX_ROWS}; split the file")
        except csv.Error as exc:
            raise ParseError(f"CSV 解析失败：{exc}") from exc

        return rows
