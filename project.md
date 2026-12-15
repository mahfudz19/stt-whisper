# Tugas: buat service `stt-whisper` (speech-to-text self-hosted)

## Tujuan
Service HTTP kecil yang menerima file audio dan mengembalikan transkrip teks memakai `faster-whisper`. Service ini dipasang sebagai provider **Self-hosted STT** di 9router, lalu dipakai oleh bot Telegram `search-job` melalui 9router. Bot tidak memanggil service ini secara langsung.

Target utama:
- Image Docker kecil dan ringan. Tidak ada `torch`, tidak ada `openai-whisper`, tidak ada `ffmpeg` kecuali benar-benar diperlukan.
- Deploy ke Cloud Run dengan free tier: `min-instances 0`, scale to zero.
- Aman dari pemakaian pihak luar (endpoint publik, tapi terkunci dengan token).
- Tidak menyimpan audio maupun transkrip ke disk atau log.

## Kontrak API (wajib, format OpenAI)
- `POST /v1/audio/transcriptions`
- Request: `multipart/form-data` dengan field:
  - `file` (wajib): file audio
  - `model` (opsional, diabaikan atau dicocokkan dengan `WHISPER_MODEL`)
  - `language` (opsional, default `id`)
- Response `200`: `{"text": "<transkrip>"}`
- Response error: JSON `{"error": {"message": "...", "type": "...", "code": "..."}}` dengan status yang tepat (`400`, `401`, `413`, `415`, `500`, `503`).
- `GET /healthz` mengembalikan `{"status": "ok"}` tanpa auth. Dipakai untuk cek hidup.

Cocokkan kontrak ini dengan `transcribe()` di `search-job/src/utils/files.py`. Kalau dashboard 9router untuk Self-hosted STT meminta format lain (URL, nama field, cara auth), ikuti 9router dan catat perbedaannya di README.

## Keamanan (wajib)
1. **Auth token.** Setiap request ke `/v1/audio/transcriptions` harus membawa `Authorization: Bearer <STT_API_KEY>`. Bandingkan dengan `hmac.compare_digest`. Tanpa token yang cocok, balas `401` tanpa memproses body.
2. **Token dari env, bukan kode.** `STT_API_KEY` dibaca dari environment Cloud Run (Secret Manager atau env). Jangan commit token. Tambahkan `.env` ke `.gitignore`. Sediakan `.env.example` tanpa nilai asli.
3. **Batas ukuran.** Tolak file lebih dari `MAX_UPLOAD_MB` (default `10`) dengan `413`. Cek ukuran sebelum membaca seluruh body ke memori jika memungkinkan.
4. **Validasi tipe.** Terima hanya ekstensi/MIME audio yang umum: `ogg`, `oga`, `opus`, `mp3`, `wav`, `m4a`, `mp4`, `webm`, `flac`. Lainnya balas `415`.
5. **Batas durasi.** Batasi durasi audio (misal 5 menit). Tolak yang lebih panjang dengan `413` atau `400`, supaya tidak menghabiskan CPU dan timeout.
6. **Privasi.** Audio hanya ada di memori (`io.BytesIO` atau `tempfile` yang langsung dihapus). Jangan simpan ke bucket, disk permanen, atau database. Jangan log isi audio maupun teks transkrip. Log hanya: waktu, ukuran file, durasi, latensi, status.
7. **Concurrency terbatas.** Satu model dimuat sekali saat startup. Jalankan satu transkripsi dalam satu waktu per instance (`--concurrency 1` di Cloud Run).
8. **Tidak ada `DEBUG` di produksi.** Matikan stack trace di response. Error internal balas pesan generik, detail hanya di log server.
9. **Container non-root.** Jalankan proses sebagai user non-root di Dockerfile.
10. **Dependensi terkunci.** Pin versi di `requirements.txt`.

## Model dan performa
- Library: `faster-whisper` (CTranslate2, tanpa torch).
- Model default: `small` dengan `compute_type="int8"` (lebih baik untuk bahasa Indonesia daripada `base`). Jadikan `WHISPER_MODEL` env var.
- Pra-unduh model saat build Docker (atau cache di layer), supaya cold start tidak mengunduh ulang dari internet.
- Load model di level modul atau startup event, bukan per request.
- `device="cpu"`. Tidak perlu GPU.
- `beam_size=1` atau `5`, pilih yang cepat dan cukup akurat. Catat pilihan di README.
- `vad_filter=True` untuk membuang bagian hening.

## Konfigurasi Cloud Run (dokumentasikan di README)
- Memory: 2 GiB
- CPU: 1
- `--concurrency 1`
- `--max-instances 1`
- `--min-instances 0`
- Timeout request: 300 detik
- `--allow-unauthenticated` (auth ditangani token di aplikasi, karena 9router tidak mengirim identity token GCP)
- Env: `STT_API_KEY` (secret), `WHISPER_MODEL=small`, `MAX_UPLOAD_MB=10`, `MAX_AUDIO_SECONDS=300`

Cold start akan memuat model beberapa detik. Jelaskan ini di README.

## Struktur repo
```text
stt-whisper/
  Dockerfile
  requirements.txt      # faster-whisper, fastapi, uvicorn, python-multipart (pin versi)
  app.py                # satu app FastAPI, satu endpoint transkripsi, satu healthz
  test_app.py           # test ringan: auth ditolak tanpa token, 413 untuk file besar, 415 untuk tipe salah
  .env.example
  .gitignore
  README.md             # cara jalan lokal, deploy Cloud Run, cara pasang ke 9router
```

Jangan tambah framework test, cukup `pytest` atau assert sederhana. Jangan tambah layer, folder, atau abstraksi yang tidak diminta.

## Dockerfile
- Base `python:3.13-slim`
- Install dependensi dulu (layer cache), lalu copy kode
- Pra-unduh model `small` int8 saat build
- `USER` non-root
- `CMD` menjalankan `uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080}`
- Target ukuran image di bawah 500 MB. Laporkan ukuran dengan `docker images`.

## Integrasi dengan search-job (di luar repo ini)
Di dashboard 9router, buka **Media Providers > Speech To Text > Self-hosted STT**, tambahkan connection dengan:
- Base URL: URL Cloud Run `stt-whisper` (tanpa path tambahan, sesuai format yang diminta 9router)
- API key: nilai `STT_API_KEY`
- Model: nama yang ditampilkan 9router setelah connection dibuat

Lalu di `.env` bot, set `STT_MODEL` ke nama model itu. Bot tidak perlu diubah.

## Verifikasi (wajib sebelum dianggap selesai)
1. `pytest test_app.py` lulus.
2. Build Docker berhasil. Catat ukuran image.
3. Jalankan lokal, lalu kirim WAV hening dan satu file ogg nyata:
   ```bash
   curl -H "Authorization: Bearer $STT_API_KEY" -F "file=@sample.ogg" -F "language=id" http://localhost:8080/v1/audio/transcriptions
   ```
4. Tanpa token, request harus `401`. File 11 MB harus `413`. Tipe `.txt` harus `415`.
5. Deploy ke Cloud Run, ulangi langkah 3 ke URL publik.
6. Pastikan log tidak berisi isi audio atau transkrip (cek `gcloud run services logs read`).

## Di luar scope (jangan dikerjakan)
- Diarization (pemisah pembicara)
- Terjemahan
- Streaming partial result
- Penyimpanan riwayat transkrip
- Antarmuka web
- Auto-scaling di luar `max-instances 1`

Setelah selesai, laporkan: ukuran image, latensi untuk sampel 30 detik, cold start yang terukur, dan hasil tiap langkah verifikasi.