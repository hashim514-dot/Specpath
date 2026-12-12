"""FastAPI application entry point for SpecPath local development."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.admin import router as admin_router
from app.api.routes.assessments import router as assessments_router
from app.api.routes.health import router as health_router
from app.api.routes.machines import router as machines_router
from app.api.routes.profile import router as profile_router
from app.api.routes.roadmap import resources_router, router as roadmap_router
from app.core.config import settings


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="SpecPath local development API foundation.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(machines_router)
    app.include_router(profile_router)
    app.include_router(assessments_router)
    app.include_router(admin_router)
    app.include_router(roadmap_router)
    app.include_router(resources_router)
    return app


app = create_app()
