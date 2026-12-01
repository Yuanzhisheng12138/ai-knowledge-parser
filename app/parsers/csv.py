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

# 表格类数据不做无限展开：超出部分截断并写入 warnings，
# 避免超大导出文件把解析与向量化拖垮。
MAX_ROWS = 2000
MAX_COLUMNS = 60
SNIFF_BYTES = 8192


class CsvParser(BaseParser):
    """基于标准库 csv 的解析器：整个文件输出 heading + 单个 table。"""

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
                            "truncated": len(rows) >= MAX_ROWS or width >= MAX_COLUMNS,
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
        truncated_rows = False
        truncated_columns = False

        try:
            for row in reader:
                if not any(cell.strip() for cell in row):
                    continue
                if len(row) > MAX_COLUMNS:
                    row = row[:MAX_COLUMNS]
                    truncated_columns = True
                rows.append([cell.strip() for cell in row])
                if len(rows) >= MAX_ROWS:
                    truncated_rows = True
                    break
        except csv.Error as exc:
            raise ParseError(f"CSV 解析失败：{exc}") from exc

        if truncated_rows:
            warnings.append(f"行数超过 {MAX_ROWS} 行，已截断，仅解析前 {MAX_ROWS} 行")
        if truncated_columns:
            warnings.append(f"列数超过 {MAX_COLUMNS} 列，已截断，仅解析前 {MAX_COLUMNS} 列")
        return rows
