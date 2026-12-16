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
docker run --rm -p 8080:8080 --env-file .env stt-whisper
```

## Deploy ke Cloud Run (GitHub Actions)

Deploy dijalankan otomatis oleh [.github/workflows/deploy.yml](.github/workflows/deploy.yml) saat push ke branch `master` atau melalui `workflow_dispatch`.

Setup di GitHub repository (**Settings**):
1. **Secrets and variables → Actions → Repository secrets**:
   - `GCP_PROJECT_ID`: ID project GCP
   - `GCP_SA_KEY`: isi JSON Service Account key (role `Cloud Run Admin`, `Artifact Registry Writer`, `Service Account User`)
2. **Environments → `ENV_VARS` → Environment secrets**:
   - `STT_API_KEY`: token bearer untuk endpoint transkripsi

Variabel `WHISPER_MODEL=small`, `MAX_UPLOAD_MB=10`, dan `MAX_AUDIO_SECONDS=300` sudah diset otomatis di workflow.

Konfigurasi Cloud Run yang diterapkan:
- Region `asia-southeast2`, Memory `2Gi`, CPU `1`, `--concurrency 1`, `--min-instances 0`, `--max-instances 1`, `--timeout 300`.
- `--min-instances 0` membuat instance scale to zero; cold start pertama kali memuat model `small` ke memori beberapa detik.
- `--allow-unauthenticated` dipakai karena 9router hanya mengirim `Authorization: Bearer <STT_API_KEY>`, bukan identity token GCP.

## Integrasi ke Bot / Agent
Panggil langsung endpoint `stt-whisper` dari bot atau agent Anda:
- **Endpoint:** `POST <URL_SERVICE>/v1/audio/transcriptions`
- **Header:** `Authorization: Bearer <STT_API_KEY>`
- **Body (`multipart/form-data`):** `file` (audio), `language` (opsional, default `id`)

*(Catatan: `nine-router` saat ini mengunci endpoint `selfhosted-stt` ke `http://localhost:8080/v1/audio/transcriptions`, sehingga untuk deployment terpisah di Cloud Run lebih praktis memanggil `stt-whisper` langsung.)*
