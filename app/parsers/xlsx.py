from __future__ import annotations

import logging
from io import BytesIO

from openpyxl import load_workbook

from app.errors import ParseError
from app.parsers.base import BaseParser, ParseContext
from app.parsers.utils import page_meta, stringify_cell
from app.schemas.models import Block, ParseResult, TableData

logger = logging.getLogger(__name__)

# 与 CSV 解析保持一致的行列上限：超大导出文件只取前一部分并写入 warning，
# 避免解析与向量化被无关明细淹没。
MAX_ROWS = 2000
MAX_COLUMNS = 60


class XlsxParser(BaseParser):
    """基于 openpyxl 的 Excel 解析器：每个工作表输出 heading + table。"""

    name = "openpyxl"
    extensions = ("xlsx", "xlsm")

    def parse(self, context: ParseContext) -> ParseResult:
        try:
            workbook = load_workbook(BytesIO(context.data), data_only=True, read_only=True)
        except Exception as exc:
            raise ParseError(f"Excel 读取失败：{exc}") from exc

        blocks: list[Block] = []
        warnings = ["Excel 不包含页码信息，所有 block 的 page 为 null"]
        worksheets = list(workbook.worksheets)
        if not worksheets:
            warnings.append("Excel 文件中没有工作表")

        try:
            for worksheet in worksheets:
                sheet_name = worksheet.title
                blocks.append(
                    Block(
                        type="heading",
                        level=1,
                        page=None,
                        text=sheet_name,
                        meta={"sheet": sheet_name, **page_meta(None)},
                    )
                )

                rows: list[list[str]] = []
                truncated = False
                for row in worksheet.iter_rows(values_only=True):
                    cells = [stringify_cell(value) for value in row]
                    if len(cells) > MAX_COLUMNS:
                        cells = cells[:MAX_COLUMNS]
                        truncated = True
                    if not any(cells):
                        continue
                    rows.append(cells)
                    if len(rows) >= MAX_ROWS:
                        truncated = True
                        break

                if not rows:
                    warnings.append(f"工作表「{sheet_name}」为空，已跳过表格内容")
                    continue

                if truncated:
                    warnings.append(
                        f"工作表「{sheet_name}」超过 {MAX_ROWS} 行或 {MAX_COLUMNS} 列，已截断"
                    )
                width = max(len(row) for row in rows)
                rows = [row + [""] * (width - len(row)) for row in rows]
                blocks.append(
                    Block(
                        type="table",
                        page=None,
                        text="",
                        table=TableData(rows=rows),
                        meta={"sheet": sheet_name, **page_meta(None)},
                    )
                )
        finally:
            workbook.close()

        document = self.build_document(context, page_count=None, warnings=warnings)
        return ParseResult(document=document, blocks=blocks)
