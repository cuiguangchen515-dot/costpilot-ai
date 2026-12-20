"""Health & capability endpoint — reports what is verified vs not."""
from __future__ import annotations

from fastapi import APIRouter

from ..core.config import get_settings

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    return {
        "service": settings.app_name,
        "version": settings.version,
        "status": "ok",
        "eda_bridge_configured": bool(settings.easyeda_bridge_url),
        # NOTE: these are the *interface* capabilities of this skeleton.
        # Real EDA execution is verified separately and must not be claimed here.
        "modules": {
            "project_crud": True,
            "data_model": True,
            "easyeda_adapter": "interface_only",
            "llm_adapter": "interface_only",
            "schematic_engine": "not_implemented",
            "pcb_engine": "not_implemented",
            "optimization_engine": "not_implemented",
            "validation_engine": "not_implemented",
        },
    }
