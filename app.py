import asyncio
import hmac
import logging
import os
import re
import time
from contextlib import asynccontextmanager
from io import BytesIO

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio
from starlette.datastructures import UploadFile

logger = logging.getLogger("stt-whisper")

ALLOWED_EXT = {"ogg", "oga", "opus", "mp3", "wav", "m4a", "mp4", "webm", "flac"}
SAMPLE_RATE = 16000
MULTIPART_OVERHEAD = 64 * 1024  # boundary dan field lain di body multipart


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.model = WhisperModel(os.environ.get("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
    app.state.lock = asyncio.Lock()
    yield


app = FastAPI(lifespan=lifespan)


def error(status: int, type_: str, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"message": message, "type": type_, "code": code}}, status_code=status)


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.post("/v1/audio/transcriptions")
async def transcriptions(request: Request):
    started = time.perf_counter()

    key = os.environ.get("STT_API_KEY", "")
    if not key:
        return error(503, "server_error", "not_configured", "STT_API_KEY belum diset")
    auth = request.headers.get("authorization", "")
    if not hmac.compare_digest(auth.encode(), f"Bearer {key}".encode()):
        return error(401, "authentication_error", "invalid_api_key", "token tidak valid")

    max_bytes = int(os.environ.get("MAX_UPLOAD_MB", "10")) * 1024 * 1024
    # ponytail: batas hanya dari Content-Length, body chunked tanpa header ini belum dibatasi. add when dipakai di luar Cloud Run.
    if int(request.headers.get("content-length", "0")) > max_bytes + MULTIPART_OVERHEAD:
        return error(413, "invalid_request_error", "file_too_large", "file terlalu besar")

    form = await request.form()
    upload = form.get("file")
    if not isinstance(upload, UploadFile):
        return error(400, "invalid_request_error", "missing_file", "field file wajib")
    ext = os.path.splitext(upload.filename or "")[1].lower().lstrip(".")
    if ext not in ALLOWED_EXT:
        return error(415, "invalid_request_error", "unsupported_format", "format audio tidak didukung")
    language = form.get("language") or "id"
    if not isinstance(language, str) or not re.fullmatch(r"[a-z]{2,3}", language):
        return error(400, "invalid_request_error", "invalid_language", "kode bahasa tidak valid")

    data = await upload.read(max_bytes + 1)
    if len(data) > max_bytes:
        return error(413, "invalid_request_error", "file_too_large", "file terlalu besar")
    try:
        audio = decode_audio(BytesIO(data))
    except Exception:
        return error(400, "invalid_request_error", "invalid_audio", "file audio tidak bisa dibaca")
    seconds = len(audio) / SAMPLE_RATE
    if seconds > int(os.environ.get("MAX_AUDIO_SECONDS", "300")):
        return error(413, "invalid_request_error", "audio_too_long", "audio terlalu panjang")

    model = request.app.state.model

    def run():
        segments, _ = model.transcribe(audio, language=language, beam_size=1, vad_filter=True)
        return "".join(s.text for s in segments).strip()

    try:
        async with request.app.state.lock:
            text = await asyncio.to_thread(run)
    except Exception:
        logger.exception("transcription failed")
        return error(500, "server_error", "internal_error", "transkripsi gagal")

    logger.info("transcribe ok size=%d audio_s=%.1f latency_s=%.2f", len(data), seconds, time.perf_counter() - started)
    return {"text": text}
