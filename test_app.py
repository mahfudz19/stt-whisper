from fastapi.testclient import TestClient

from app import app

URL = "/v1/audio/transcriptions"
KEY = "test-key"
AUTH = {"Authorization": f"Bearer {KEY}"}


def test_tanpa_token_ditolak(monkeypatch):
    monkeypatch.setenv("STT_API_KEY", KEY)
    r = TestClient(app).post(URL, files={"file": ("a.ogg", b"x", "audio/ogg")})
    assert r.status_code == 401


def test_file_terlalu_besar_413(monkeypatch):
    monkeypatch.setenv("STT_API_KEY", KEY)
    monkeypatch.setenv("MAX_UPLOAD_MB", "10")
    big = b"0" * (11 * 1024 * 1024)
    r = TestClient(app).post(URL, headers=AUTH, files={"file": ("a.ogg", big, "audio/ogg")})
    assert r.status_code == 413


def test_tipe_salah_415(monkeypatch):
    monkeypatch.setenv("STT_API_KEY", KEY)
    r = TestClient(app).post(URL, headers=AUTH, files={"file": ("a.txt", b"hai", "text/plain")})
    assert r.status_code == 415
