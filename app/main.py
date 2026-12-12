"""FastAPI application entry point for BUSINESS-WORKFLOW-AUTOMATION-AGENT."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes.admin_routes import router as admin_router
from app.api.routes.approval_routes import router as approval_router
from app.api.routes.auth_routes import router as auth_router
from app.api.routes.rag_routes import router as rag_router
from app.core.config import get_settings
from app.database.connection import get_database, get_neon_database

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.auto_init_db:
        get_database().apply_schema()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Autonomous Business Workflow Automation Assistant (Auth/RBAC + RAG + HITL Approvals + Neon PostgreSQL)",
    lifespan=lifespan,
)

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(rag_router)
app.include_router(approval_router)


@app.get("/health", tags=["System"])
def health_check() -> dict[str, object]:
    """Verify Neon PostgreSQL and SQLite connectivity."""
    db_status: dict[str, object]
    try:
        db_status = get_neon_database().health()
    except Exception as exc:
        db_status = {"backend": "postgresql", "status": "error", "detail": str(exc)}

    return {
        "status": "ok",
        "environment": settings.app_env,
        "database": db_status,
    }


FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
