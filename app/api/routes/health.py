from fastapi import APIRouter

from app.config import settings

router = APIRouter(tags=["health"])


@router.get("/api/health")
async def health() -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": "0.2.0",
        "storage": "none",
        "whisper_model": settings.whisper_model,
        "whisper_device": settings.resolved_whisper_device,
    }
