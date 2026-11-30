from __future__ import annotations

import logging
import time
import uuid
from typing import Optional

from fastapi import FastAPI, Request
from starlette.middleware.base import BaseHTTPMiddleware

from app import __version__
from app.api.errors import register_exception_handlers
from app.api.routes import router
from app.config import Settings, get_settings
from app.logging_config import configure_logging, request_id_ctx

logger = logging.getLogger("app.request")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """为每个请求生成 request_id、记录耗时并写入响应头。"""

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        token = request_id_ctx.set(request_id)
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.info(
                "http request",
                extra={
                    "http_method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            request_id_ctx.reset(token)


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title="AI Knowledge Parser",
        version=__version__,
        description=(
            "文档解析服务：解析 PDF、Word、Excel、Markdown、纯文本，"
            "返回保留标题层级、页码与表格结构的统一 JSON。"
        ),
        docs_url="/docs",
        redoc_url=None,
    )
    application.state.settings = settings
    application.add_middleware(RequestContextMiddleware)
    register_exception_handlers(application)
    application.include_router(router)
    return application


app = create_app()


def run() -> None:
    """控制台入口：``ai-knowledge-parser``。"""

    import uvicorn

    settings = get_settings()
    uvicorn.run(app, host=settings.host, port=settings.port, log_config=None)


if __name__ == "__main__":  # pragma: no cover
    run()
