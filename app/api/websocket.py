import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.models.schemas import JobStatus, ProgressMessage

router = APIRouter()


@router.websocket("/ws/transcriptions/{job_id}")
async def transcription_progress(websocket: WebSocket, job_id: str) -> None:
    from app.services.transcription_service import TranscriptionError, transcription_service

    await websocket.accept()
    done = asyncio.Event()

    async def on_progress(job: dict, message: str | None = None) -> None:
        payload = ProgressMessage(
            job_id=job["job_id"],
            status=JobStatus(job["status"]),
            progress=job.get("progress", 0.0),
            message=message,
            language=job.get("detected_language"),
        )
        await websocket.send_text(payload.model_dump_json())
        if job["status"] in (JobStatus.COMPLETED.value, JobStatus.FAILED.value):
            done.set()

    transcription_service.register_progress_callback(job_id, on_progress)

    try:
        try:
            job = await transcription_service.get_job(job_id)
        except TranscriptionError:
            await websocket.send_text(
                ProgressMessage(
                    job_id=job_id,
                    status=JobStatus.FAILED,
                    progress=0,
                    message="Trabajo no encontrado",
                ).model_dump_json()
            )
            return

        await on_progress(job, "Conectado")

        if not done.is_set():
            # Esperar actualizaciones hasta completar o desconectar
            waiter = asyncio.create_task(done.wait())
            receiver = asyncio.create_task(websocket.receive_text())
            done_set, _ = await asyncio.wait(
                {waiter, receiver},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in done_set:
                task.cancel()

    except WebSocketDisconnect:
        pass
    finally:
        transcription_service.unregister_progress_callbacks(job_id)
