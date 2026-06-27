import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_health() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/health")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["storage"] == "none"


@pytest.mark.asyncio
async def test_transcribe_rejects_bad_extension() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/transcriptions",
            files={"file": ("virus.exe", b"fake", "application/octet-stream")},
        )
        assert res.status_code == 400


@pytest.mark.asyncio
async def test_transcribe_accepts_audio_and_returns_job_id() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/transcriptions",
            files={"file": ("test.wav", b"RIFFfake", "audio/wav")},
            data={"language": "es"},
        )
        assert res.status_code == 200
        body = res.json()
        assert "job_id" in body
        assert body["status"] == "pending"
