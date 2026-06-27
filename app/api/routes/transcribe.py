import asyncio
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.config import settings
from app.models.schemas import JobResultResponse, JobStatus, SegmentSchema, TranscribeResponse
from app.services.transcription_service import TranscriptionError, segments_to_srt, transcription_service
from fastapi.responses import PlainTextResponse, Response

router = APIRouter(prefix="/api/transcriptions", tags=["transcriptions"])


def _validate_extension(filename: str) -> None:
    ext = Path(filename).suffix.lower()
    if ext not in settings.allowed_extensions:
        allowed = ", ".join(sorted(settings.allowed_extensions))
        raise HTTPException(status_code=400, detail=f"Extensión no permitida ({ext}). Permitidas: {allowed}")


@router.post("", response_model=TranscribeResponse)
async def transcribe_audio(
    file: UploadFile = File(...),
    language: str | None = Form(default=None),
) -> TranscribeResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Nombre de archivo requerido")

    _validate_extension(file.filename)

    ext = Path(file.filename).suffix.lower()
    temp_path = settings.temp_dir / f"{uuid.uuid4()}{ext}"

    try:
        content = await file.read()
        temp_path.write_bytes(content)
    except Exception as exc:
        temp_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Error al recibir audio: {exc}") from exc

    lang = language.strip() if language and language.strip() else None
    job = await transcription_service.create_job(language=lang)
    asyncio.create_task(transcription_service.run_transcription(job["job_id"], temp_path))

    return TranscribeResponse(job_id=job["job_id"], status=JobStatus.PENDING)


@router.get("/{job_id}", response_model=JobResultResponse)
async def get_transcription(job_id: str) -> JobResultResponse:
    try:
        job = await transcription_service.get_job(job_id)
    except TranscriptionError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    segments = [SegmentSchema(**s) for s in job["segments"]] if job.get("segments") else None

    return JobResultResponse(
        job_id=job["job_id"],
        status=JobStatus(job["status"]),
        progress=job.get("progress", 0.0),
        language=job.get("detected_language") or job.get("language"),
        text=job.get("text"),
        segments=segments,
        error=job.get("error"),
    )


@router.get("/{job_id}/download.txt")
async def download_txt(job_id: str) -> PlainTextResponse:
    try:
        job = await transcription_service.get_job(job_id)
    except TranscriptionError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if job["status"] != JobStatus.COMPLETED.value or not job.get("text"):
        raise HTTPException(status_code=400, detail="La transcripción aún no está lista")

    return PlainTextResponse(
        content=job["text"],
        headers={"Content-Disposition": f'attachment; filename="transcripcion-{job_id[:8]}.txt"'},
    )


@router.get("/{job_id}/download.srt")
async def download_srt(job_id: str) -> Response:
    try:
        job = await transcription_service.get_job(job_id)
    except TranscriptionError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if job["status"] != JobStatus.COMPLETED.value or not job.get("segments"):
        raise HTTPException(status_code=400, detail="La transcripción aún no está lista")

    return Response(
        content=segments_to_srt(job["segments"]),
        media_type="application/x-subrip",
        headers={"Content-Disposition": f'attachment; filename="transcripcion-{job_id[:8]}.srt"'},
    )
