from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from webmagic import __version__
from webmagic.api.v1.audit import router as audit_api_router
from webmagic.api.v1.leads import router as leads_api_router
from webmagic.api.v1.pages import router as pages_api_router
from webmagic.core.config import settings
from webmagic.core.database import check_db_health
from webmagic.core.redis import page_cache
from webmagic.web.admin import AdminAuthRedirect
from webmagic.web.admin import router as admin_router
from webmagic.web.public import router as public_router
from webmagic.web.templating import STATIC_DIR


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    await page_cache.connect()
    try:
        yield
    finally:
        await page_cache.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        docs_url="/api/docs" if settings.app_env == "development" else None,
        redoc_url=None,
        lifespan=lifespan,
    )

    @app.exception_handler(AdminAuthRedirect)
    async def _handle_admin_auth_redirect(
        _request: Request,
        _exc: AdminAuthRedirect,
    ) -> RedirectResponse:
        return RedirectResponse(url="/admin/login", status_code=303)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str | bool]:
        db_ok = await check_db_health()
        redis_ok = await page_cache.ping()
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": __version__,
            "database": db_ok,
            "redis": redis_ok,
        }

    app.include_router(pages_api_router)
    app.include_router(leads_api_router)
    app.include_router(audit_api_router)
    app.include_router(admin_router)
    app.include_router(public_router)

    return app


app = create_app()
