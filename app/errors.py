from __future__ import annotations

from typing import Optional


class AppError(Exception):
    """业务异常基类，由统一异常处理器转换为契约错误体。"""

    status_code: int = 500
    code: str = "internal_error"
    default_message: str = "服务内部错误"

    def __init__(
        self,
        message: Optional[str] = None,
        *,
        code: Optional[str] = None,
        status_code: Optional[int] = None,
    ) -> None:
        self.message = message or self.default_message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        super().__init__(self.message)


class InvalidRequestError(AppError):
    status_code = 400
    code = "invalid_request"
    default_message = "请求参数不合法"


class EmptyFileError(AppError):
    status_code = 400
    code = "invalid_file"
    default_message = "上传文件为空"


class UnsupportedFileTypeError(AppError):
    status_code = 415
    code = "unsupported_file_type"
    default_message = "不支持的文件类型"


class FileTooLargeError(AppError):
    status_code = 413
    code = "file_too_large"
    default_message = "文件大小超过限制"


class ParseError(AppError):
    status_code = 422
    code = "parse_failed"
    default_message = "文档解析失败"


class ParseTimeoutError(AppError):
    status_code = 504
    code = "parse_timeout"
    default_message = "文档解析超时"
