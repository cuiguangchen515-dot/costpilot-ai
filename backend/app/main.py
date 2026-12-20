"""FastAPI application entrypoint for CostPilot AI backend."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import design, health, projects, schematic, studio
from .core.config import get_settings
from .core.exceptions import register_exception_handlers
from .core.logging import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description="面向嘉立创 EDA 的 AI 硬件设计与优化智能体 — backend.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    app.include_router(health.router, prefix="/api")
    app.include_router(studio.router, prefix="/api")
    app.include_router(projects.router, prefix="/api")
    app.include_router(design.router, prefix="/api")
    app.include_router(schematic.router, prefix="/api")

    return app


app = create_app()
