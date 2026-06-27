import os
import tempfile
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


@lru_cache
def detect_cuda_available() -> bool:
    try:
        import ctranslate2

        return bool(ctranslate2.get_supported_compute_types("cuda"))
    except Exception:
        return False


def resolve_whisper_device(requested: str) -> str:
    if requested == "auto":
        return "cuda" if detect_cuda_available() else "cpu"
    return requested


def resolve_compute_type(device: str, requested: str) -> str:
    if requested != "auto":
        return requested
    return "float16" if device == "cuda" else "int8"


def parse_cors_origins(raw: str) -> list[str]:
    if raw.strip() == "*":
        return ["*"]
    return [o.strip() for o in raw.split(",") if o.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "LocalScribe"
    host: str = "0.0.0.0"
    port: int = 8000

    # Whisper
    whisper_model: str = "base"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"

    # Sin persistencia: jobs solo en memoria (segundos hasta limpiar tras completar)
    job_ttl_seconds: int = 1800

    # Archivos temporales del SO; se borran al terminar cada transcripción
    temp_dir: Path = Path(tempfile.gettempdir()) / "localscribe"

    # CORS: "*" en producción o lista separada por comas
    cors_origins_raw: str = "http://localhost:5173,http://127.0.0.1:5173"

    allowed_extensions: set[str] = {
        ".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".wma", ".webm", ".opus", ".mp4", ".mkv"
    }

    @property
    def cors_origins(self) -> list[str]:
        return parse_cors_origins(self.cors_origins_raw)

    @property
    def resolved_whisper_device(self) -> str:
        return resolve_whisper_device(self.whisper_device)

    @property
    def resolved_compute_type(self) -> str:
        return resolve_compute_type(self.resolved_whisper_device, self.whisper_compute_type)


settings = Settings()
settings.temp_dir.mkdir(parents=True, exist_ok=True)
