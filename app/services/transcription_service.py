import asyncio
import re
import time
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any, Callable, Optional

from faster_whisper import WhisperModel

from app.config import settings
from app.models.schemas import JobStatus

_PHRASE_END = re.compile(r"[,.?!:;]$")


class TranscriptionError(Exception):
    pass


def format_line_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    minutes, secs = divmod(total, 60)
    return f"[{minutes}:{secs:02d}]"


def format_srt_timestamp(seconds: float) -> str:
    td = timedelta(seconds=max(0, seconds))
    total_seconds = int(td.total_seconds())
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def segments_to_srt(segments: list[dict]) -> str:
    lines: list[str] = []
    for i, seg in enumerate(segments, start=1):
        start = format_srt_timestamp(seg["start"])
        end = format_srt_timestamp(seg["end"])
        text = seg["text"].strip()
        lines.append(f"{i}\n{start} --> {end}\n{text}\n")
    return "\n".join(lines)


def segments_to_timestamped_text(segments: list[dict]) -> str:
    lines: list[str] = []
    for seg in segments:
        text = seg["text"].strip()
        if not text:
            continue
        lines.append(f"{format_line_timestamp(seg['start'])} {text}")
    return "\n".join(lines)


def _words_to_phrase_segments(raw_segments: list[Any]) -> list[dict]:
    phrases: list[dict] = []
    buffer: list[str] = []
    phrase_start: float | None = None
    phrase_end: float = 0.0

    def flush() -> None:
        nonlocal buffer, phrase_start, phrase_end
        text = "".join(buffer).strip()
        if text and phrase_start is not None:
            phrases.append({"start": phrase_start, "end": phrase_end, "text": text})
        buffer = []
        phrase_start = None

    for segment in raw_segments:
        words = getattr(segment, "words", None)
        if not words:
            text = segment.text.strip()
            if text:
                phrases.append({"start": segment.start, "end": segment.end, "text": text})
            continue

        for word in words:
            if phrase_start is None:
                phrase_start = word.start
            buffer.append(word.word)
            phrase_end = word.end
            if _PHRASE_END.search(word.word.strip()):
                flush()

    flush()
    return phrases


class TranscriptionService:
    """Transcripción en memoria. Sin base de datos ni historial en disco."""

    def __init__(self) -> None:
        self._model: WhisperModel | None = None
        self._model_lock = asyncio.Lock()
        self._jobs: dict[str, dict] = {}
        self._progress_callbacks: dict[str, list[Callable]] = {}

    async def _get_model(self) -> WhisperModel:
        async with self._model_lock:
            if self._model is None:
                loop = asyncio.get_event_loop()
                device = settings.resolved_whisper_device
                compute_type = settings.resolved_compute_type
                self._model = await loop.run_in_executor(
                    None,
                    lambda: WhisperModel(
                        settings.whisper_model,
                        device=device,
                        compute_type=compute_type,
                    ),
                )
            return self._model

    def register_progress_callback(self, job_id: str, callback: Callable) -> None:
        self._progress_callbacks.setdefault(job_id, []).append(callback)

    def unregister_progress_callbacks(self, job_id: str) -> None:
        self._progress_callbacks.pop(job_id, None)

    async def _notify_progress(self, job: dict, message: str | None = None) -> None:
        self._jobs[job["job_id"]] = job
        for cb in self._progress_callbacks.get(job["job_id"], []):
            try:
                result = cb(job, message)
                if asyncio.iscoroutine(result):
                    await result
            except Exception:
                pass

    def _schedule_cleanup(self, job_id: str) -> None:
        async def _cleanup() -> None:
            await asyncio.sleep(settings.job_ttl_seconds)
            self._jobs.pop(job_id, None)
            self._progress_callbacks.pop(job_id, None)

        asyncio.create_task(_cleanup())

    async def create_job(self, language: Optional[str] = None) -> dict:
        job_id = str(uuid.uuid4())
        job = {
            "job_id": job_id,
            "status": JobStatus.PENDING.value,
            "progress": 0.0,
            "language": language,
            "detected_language": None,
            "text": None,
            "segments": [],
            "error": None,
            "created_at": time.time(),
        }
        self._jobs[job_id] = job
        return job

    def _transcribe_sync(
        self,
        model: WhisperModel,
        audio_path: Path,
        language: Optional[str],
        progress_queue: asyncio.Queue,
        loop: asyncio.AbstractEventLoop,
    ) -> dict:
        segments_iter, info = model.transcribe(
            str(audio_path),
            language=language,
            beam_size=5,
            vad_filter=True,
            word_timestamps=True,
        )

        detected = info.language
        duration = info.duration or 0
        raw_segments = list(segments_iter)
        segments = _words_to_phrase_segments(raw_segments)

        if not segments:
            segments = [
                {"start": seg.start, "end": seg.end, "text": seg.text.strip()}
                for seg in raw_segments
                if seg.text.strip()
            ]

        for seg in raw_segments:
            progress = min(99.0, (seg.end / duration) * 100) if duration > 0 else 0.0
            loop.call_soon_threadsafe(
                progress_queue.put_nowait,
                {"progress": progress, "detected_language": detected},
            )

        return {
            "detected_language": detected,
            "text": segments_to_timestamped_text(segments),
            "segments": segments,
        }

    async def run_transcription(self, job_id: str, audio_path: Path) -> None:
        job = self._jobs.get(job_id)
        if not job:
            return

        job["status"] = JobStatus.TRANSCRIBING.value
        job["progress"] = 0.0
        await self._notify_progress(job, "Cargando modelo...")

        try:
            model = await self._get_model()
            await self._notify_progress(job, "Transcribiendo audio...")

            loop = asyncio.get_event_loop()
            progress_queue: asyncio.Queue = asyncio.Queue()
            job["_transcription_done"] = False

            async def consume_progress() -> None:
                while True:
                    try:
                        update = await asyncio.wait_for(progress_queue.get(), timeout=0.5)
                    except asyncio.TimeoutError:
                        if job.get("_transcription_done"):
                            break
                        continue
                    job["progress"] = update["progress"]
                    if update.get("detected_language"):
                        job["detected_language"] = update["detected_language"]
                    await self._notify_progress(job)

            consumer_task = asyncio.create_task(consume_progress())
            result = await loop.run_in_executor(
                None,
                lambda: self._transcribe_sync(
                    model, audio_path, job.get("language"), progress_queue, loop
                ),
            )
            job["_transcription_done"] = True
            await consumer_task

            job["status"] = JobStatus.COMPLETED.value
            job["progress"] = 100.0
            job["detected_language"] = result["detected_language"]
            job["text"] = result["text"]
            job["segments"] = result["segments"]
            await self._notify_progress(job, "Transcripción completada")

        except Exception as exc:
            job["status"] = JobStatus.FAILED.value
            job["error"] = str(exc)
            await self._notify_progress(job, f"Error: {exc}")
        finally:
            audio_path.unlink(missing_ok=True)
            self._schedule_cleanup(job_id)

    async def get_job(self, job_id: str) -> dict:
        job = self._jobs.get(job_id)
        if not job:
            raise TranscriptionError(f"Trabajo no encontrado o expirado: {job_id}")
        return job


transcription_service = TranscriptionService()
