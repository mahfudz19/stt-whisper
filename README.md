# stt-whisper

Service HTTP speech-to-text kompatibel OpenAI (`POST /v1/audio/transcriptions`) menggunakan `faster-whisper` (`small`, `int8`, CPU).

## Pilihan Model & Performa
- `WHISPER_MODEL=small`, `compute_type="int8"`, `device="cpu"`
- `beam_size=1`: dipilih agar latensi CPU tetap rendah dengan akurasi cukup untuk Bahasa Indonesia.
- `vad_filter=True`: memotong bagian hening sebelum transkripsi.
- **Ukuran image Docker:** bobot `faster-whisper-small` sendiri ~485 MB sehingga total image di atas target 500 MB (~800 MB–1 GB). Gunakan `WHISPER_MODEL=base` jika ingin image lebih kecil (akurasi Bahasa Indonesia lebih rendah).

## Jalan Lokal

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest httpx
python -m pytest test_app.py -q
sed "s/ganti-dengan-token-rahasia/$(openssl rand -hex 32)/" .env.example > .env
STT_API_KEY=dev python -m uvicorn app:app --port 8080
```

Tes endpoint:

```bash
curl -H "Authorization: Bearer dev" -F "file=@sample.ogg" -F "language=id" http://localhost:8080/v1/audio/transcriptions
```

## Build & Tes Docker

```bash
docker build --platform linux/amd64 -t stt-whisper .
docker images stt-whisper
docker run --rm -p 8080:8080 -e STT_API_KEY=dev stt-whisper
```

## Deploy ke Cloud Run

Buat secret untuk `STT_API_KEY`:

```bash
openssl rand -hex 32 | gcloud secrets create stt-api-key --data-file=-
```

Deploy service:

```bash
gcloud run deploy stt-whisper \
  --source . \
  --region asia-southeast2 \
  --memory 2Gi \
  --cpu 1 \
  --concurrency 1 \
  --min-instances 0 \
  --max-instances 1 \
  --timeout 300 \
  --allow-unauthenticated \
  --set-env-vars WHISPER_MODEL=small,MAX_UPLOAD_MB=10,MAX_AUDIO_SECONDS=300 \
  --set-secrets STT_API_KEY=stt-api-key:latest
```

Catatan:
- `--min-instances 0` membuat instance scale to zero; cold start pertama kali memuat model `small` ke memori beberapa detik.
- `--allow-unauthenticated` dipakai karena 9router hanya mengirim `Authorization: Bearer <STT_API_KEY>`, bukan identity token GCP.

## Integrasi ke 9router & search-job
1. Di dashboard 9router, buka **Media Providers > Speech To Text > Self-hosted STT**.
2. Isi **Base URL** dengan URL Cloud Run `stt-whisper` (tanpa `/v1/audio/transcriptions`, sesuaikan jika UI 9router meminta path berbeda).
3. Isi **API Key** dengan nilai `STT_API_KEY`.
4. Catat nama model yang diberikan 9router, lalu set `AI_STT_MODEL` di `.env` bot `search-job` ke nama model tersebut.
