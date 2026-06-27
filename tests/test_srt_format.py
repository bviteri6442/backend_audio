from app.services.transcription_service import (
    format_line_timestamp,
    format_srt_timestamp,
    segments_to_srt,
    segments_to_timestamped_text,
)


def test_srt_timestamp() -> None:
    assert format_srt_timestamp(0) == "00:00:00,000"
    assert format_srt_timestamp(61.5) == "00:01:01,500"


def test_line_timestamp() -> None:
    assert format_line_timestamp(0) == "[0:00]"
    assert format_line_timestamp(62) == "[1:02]"


def test_segments_to_timestamped_text() -> None:
    segments = [
        {"start": 0.0, "end": 2.0, "text": "Hola,"},
        {"start": 2.0, "end": 4.0, "text": "mundo."},
    ]
    result = segments_to_timestamped_text(segments)
    assert "[0:00] Hola," in result
    assert "[0:02] mundo." in result


def test_segments_to_srt() -> None:
    segments = [{"start": 0.0, "end": 2.5, "text": "Hola mundo"}]
    srt = segments_to_srt(segments)
    assert "Hola mundo" in srt
