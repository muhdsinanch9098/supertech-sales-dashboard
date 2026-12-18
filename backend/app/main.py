from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.sessions import SessionMiddleware

from app import auth_routes, routes_analytics, routes_imports, routes_reports, routes_transactions
from app.config import get_settings
from app.db import new_session

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}')
log = logging.getLogger("supertech")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Validate runtime settings and ensure the fixed companies exist before serving requests."""
    settings = get_settings()
    settings.assert_safe_for_runtime()
    from app.importing.service import ensure_companies

    with new_session() as db:  # seed the three fixed companies (idempotent)
        ensure_companies(db)
        db.commit()
    yield


def create_app() -> FastAPI:
    """Assemble routes and middleware with documentation exposure determined by environment."""
    settings = get_settings()
    app = FastAPI(title="Supertech Sales Intelligence", version="1.0.0", lifespan=lifespan,
                  docs_url=None if settings.app_env == "production" else "/api/docs",
                  redoc_url=None, openapi_url=None if settings.app_env == "production" else "/api/openapi.json")
    # Short-lived signed cookie that only carries the OAuth state/nonce/PKCE verifier during login.
    app.add_middleware(SessionMiddleware, secret_key=settings.secret_key or "test-only-secret", session_cookie="supertech_oauth",
                       max_age=600, same_site="lax", https_only=settings.cookie_secure)
    app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_url], allow_credentials=True,
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-CSRF-Token"])

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        """Supply default browser protections without overriding headers set by a route."""
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        if request.url.path.startswith("/api/"):
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        """Log unexpected failures server-side and return a non-sensitive error body."""
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    app.include_router(auth_routes.router)
    for r in (routes_analytics.router, routes_transactions.router, routes_imports.router, routes_reports.router):
        app.include_router(r)

    @app.get("/api/health", include_in_schema=False)
    def health():
        """Report HTTP availability without querying application data."""
        return {"status": "ok"}

    _serve_website(app, settings.static_dir)
    return app


def _serve_website(app: FastAPI, static_dir: str) -> None:
    """When hosted, serve the built website from the same address as the API (so login cookies stay first-party)."""
    root = Path(static_dir).resolve() if static_dir else None
    if root is None or not (root / "index.html").is_file():
        return

    @app.get("/{path:path}", include_in_schema=False)
    def website(path: str):
        """Return a real file if it exists inside the website folder, otherwise the app shell (client-side routing)."""
        if path == "api" or path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        candidate = (root / path).resolve()
        if path and candidate.is_file() and root in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})


app = create_app()
