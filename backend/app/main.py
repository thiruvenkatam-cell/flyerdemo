"""FastAPI application entrypoint."""
from __future__ import annotations

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1 import (admin, auth, avatars, bookings, customers, documents, finance, leads, operations, portal, quotations, reports,
                        shipments, support, users)
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import install_error_handlers
from app.core.logging import RequestContextMiddleware, SecurityHeadersMiddleware, configure_logging
from app.core.permissions import validate_catalogue


def _exact_decimals() -> None:
    """Serialise Decimal as a string so money/weights never pass through binary floating point."""
    from decimal import Decimal

    import fastapi.encoders as enc

    enc.ENCODERS_BY_TYPE[Decimal] = str


def create_app() -> FastAPI:
    _exact_decimals()
    s = get_settings()
    configure_logging(s.log_level, s.log_json)
    validate_catalogue()
    app = FastAPI(
        title="Flyer Worldwide Express CRM API",
        version="1.0.0",
        docs_url=None if s.is_production else "/api/docs",
        redoc_url=None,
        openapi_url=None if s.is_production else "/api/openapi.json",
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)
    if s.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=True,
                           allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                           allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key", "Authorization", "X-Request-ID"])
    install_error_handlers(app)

    v1 = APIRouter(prefix="/api/v1")
    for r in (auth.router, auth.portal_router, users.router, customers.router, leads.router, quotations.router, bookings.router,
              shipments.router, operations.router, documents.router, finance.router, support.router, admin.router, reports.router,
              portal.router, portal.public, avatars.router):
        v1.include_router(r)
    app.include_router(v1)

    @app.get("/api/health/live", tags=["health"])
    def live():
        return {"status": "ok"}

    @app.get("/api/health/ready", tags=["health"])
    def ready(db: Session = Depends(get_db)):
        db.execute(text("SELECT 1"))
        rev = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none() if db.execute(
            text("SELECT to_regclass('alembic_version')")).scalar() else None
        return {"status": "ok", "database": "ok", "migration": rev}

    return app


app = create_app()
