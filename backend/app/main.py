import asyncio
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import admin, auth, monitoring, public, telegram_webhook
from app.core.config import get_settings
from app.core.database import get_db
from app.services.monitoring import alert_dispatcher, run_health_checks


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        docs_url=None if settings.is_production else "/api/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    if settings.cors_origins_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins_list,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        fingerprint = f"backend:{request.method}:{request.url.path}:{type(exc).__name__}"
        try:
            await asyncio.wait_for(
                alert_dispatcher.send_alert(
                    fingerprint=fingerprint,
                    title="ERRO 500 NO BACKEND",
                    details=[
                        ("Rota", f"{request.method} {request.url.path}"),
                        ("Excecao", f"{type(exc).__name__}: {exc}"),
                    ],
                ),
                timeout=3.0,
            )
        except Exception:
            pass
        return JSONResponse(
            status_code=500,
            content={"detail": "Erro interno inesperado. Nossa equipe ja foi notificada."},
        )

    @app.get("/api/health", tags=["health"])
    async def healthcheck(db: AsyncSession = Depends(get_db)):
        healthy, payload = await run_health_checks(db)
        return JSONResponse(status_code=200 if healthy else 503, content=payload)

    app.include_router(public.router)
    app.include_router(auth.router)
    app.include_router(admin.router)
    app.include_router(monitoring.router)
    app.include_router(telegram_webhook.router)

    # Serve o frontend React compilado (SPA) quando STATIC_DIR existe (producao / Docker)
    static_root = Path(settings.static_dir) if settings.static_dir else None
    if static_root and static_root.is_dir() and (static_root / "index.html").is_file():
        assets_dir = static_root / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Endpoint nao encontrado.")

            candidate = (static_root / full_path).resolve()
            if (
                full_path
                and candidate.is_file()
                and static_root.resolve() in candidate.parents
            ):
                return FileResponse(candidate)

            return FileResponse(static_root / "index.html")

    return app


app = create_app()
