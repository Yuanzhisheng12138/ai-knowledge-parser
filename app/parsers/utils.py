from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Optional


def stringify_cell(value: Any) -> str:
    """把单元格值转换为契约要求的字符串形式。"""

    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return format(value, "g")
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    return str(value)


def decode_text(data: bytes) -> tuple[str, list[str]]:
    """依次尝试 UTF-8 与 GB18030，最后做替换解码并给出 warning。"""

    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding), []
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace"), ["无法确定文本编码，已使用 UTF-8 替换非法字符"]


def page_meta(page: Optional[int]) -> dict[str, Any]:
    """无页码信息时在 meta 中显式说明，符合服务契约。"""

    return {} if page else {"page_available": False}
