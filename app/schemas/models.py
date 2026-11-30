from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, model_validator

BlockType = Literal["heading", "paragraph", "list", "table", "image"]


class TableData(BaseModel):
    """表格内容，按行优先的二维字符串数组表示。"""

    rows: list[list[str]] = Field(default_factory=list)


class Block(BaseModel):
    """统一的内容块。"""

    type: BlockType
    level: int = Field(default=0, ge=0, le=6, description="标题层级 1-6；非标题为 0")
    page: Optional[int] = Field(
        default=None, ge=0, description="1 基页码；无页码信息时为 null 或 0"
    )
    text: str = ""
    table: Optional[TableData] = None
    meta: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_block_shape(self) -> Block:
        if self.type == "heading" and self.level == 0:
            raise ValueError("heading 类型 block 的 level 必须在 1-6 之间")
        if self.type != "heading" and self.level != 0:
            raise ValueError("非 heading 类型 block 的 level 必须为 0")
        if self.type == "table" and self.table is None:
            raise ValueError("table 类型 block 必须提供 table 数据")
        return self


class ParsedDocument(BaseModel):
    """文档级元信息。"""

    filename: str
    file_type: str
    page_count: Optional[int] = Field(default=None, ge=0)
    size_bytes: int = Field(ge=0)
    parser: str
    warnings: list[str] = Field(default_factory=list)


class ParseResult(BaseModel):
    """``POST /api/v1/parse`` 的响应体。"""

    document: ParsedDocument
    blocks: list[Block] = Field(default_factory=list)


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    """所有错误的统一响应体。"""

    error: ErrorDetail


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
