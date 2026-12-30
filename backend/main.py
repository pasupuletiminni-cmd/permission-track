from contextlib import asynccontextmanager
import logging
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import get_settings
from database import ensure_indexes, get_db
from routes.admin_routes import router as admin_router
from routes.ai_routes import router as ai_router
from routes.attendance_routes import router as attendance_router
from routes.audit_routes import router as audit_router
from routes.auth_routes import router as auth_router
from routes.pass_routes import router as pass_router
from routes.request_routes import router as request_router
from services.workflow_engine import ensure_default_workflows

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("permission_track")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    db = get_db()
    ensure_indexes(db)
    ensure_default_workflows(db)
    if db.users.count_documents({}) == 0:
        from seed import seed_demo_data
        logger.info("Empty database detected — seeding initial demo accounts and sample requests.")
        seed_demo_data(reset=False)
    logger.info("Permission Track backend initialized (env=%s)", settings.ENVIRONMENT)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Digital Campus Permission & Approval Management System — "
            "Every Permission. Every Approval. Every Record. Verified."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth_router)
    app.include_router(request_router)
    app.include_router(attendance_router)
    app.include_router(ai_router)
    app.include_router(pass_router)
    app.include_router(admin_router)
    app.include_router(audit_router)

    @app.get("/", tags=["Health"])
    def health_root():
        return {
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "tagline": "Every Permission. Every Approval. Every Record. Verified.",
            "status": "operational",
            "docs": "/docs",
        }

    return app


app = create_app()
