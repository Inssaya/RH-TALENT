"""Speech-to-text for the voice interview: one call to an OpenAI-compatible /audio/transcriptions endpoint.

Only the candidate's recording is sent (never their name or CV). Raises SpeechUnavailable when no key is configured
or the provider fails, so the interview page can ask the candidate to type that answer instead."""
import logging

import httpx

from ..config import get_settings

log = logging.getLogger("tm.speech")


class SpeechUnavailable(RuntimeError):
    pass


def available() -> bool:
    return bool(get_settings().stt_api_key)


def transcribe(data: bytes, mime: str, language: str = "") -> str:
    s = get_settings()
    if not s.stt_api_key:
        raise SpeechUnavailable("Voice answers are not available right now: please type your answer.")
    ext = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "mp4", "audio/mpeg": "mp3", "audio/wav": "wav",
           "audio/x-wav": "wav"}.get(mime.split(";")[0].strip(), "webm")
    form = {"model": s.stt_model, "response_format": "json"}
    if language in ("en", "fr"):
        form["language"] = language
    try:
        r = httpx.post(f"{s.stt_base_url.rstrip('/')}/audio/transcriptions", timeout=120,
                       headers={"Authorization": f"Bearer {s.stt_api_key}"},
                       data=form, files={"file": (f"answer.{ext}", data, mime.split(";")[0] or "audio/webm")})
        r.raise_for_status()
        return (r.json().get("text") or "").strip()
    except Exception as exc:  # noqa: BLE001
        log.warning("transcription failed: %s", exc)
        raise SpeechUnavailable("We could not transcribe this recording: please try again or type your answer.") from exc
