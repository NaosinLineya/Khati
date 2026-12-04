# Khati Backend

FastAPI backend for Khati (Milestone M1 skeleton).

## Endpoints

- `GET /health` — returns `{"status": "ok"}`
- `POST /analyze` — accepts a multipart form image upload (field name `image`) and returns placeholder JSON matching the API contract in `docs/SPEC.md`

Interactive API docs are available at `http://127.0.0.1:8000/docs` while running.

## Setup & Run (Local)

From the `backend/` directory:

```bash
python -m venv .venv
```

Activate the virtual environment:
- Windows (PowerShell): `.\.venv\Scripts\Activate.ps1`
- macOS / Linux: `source .venv/bin/activate`

Install dependencies and create `.env`:

```bash
pip install -r requirements.txt
cp .env.example .env
```

Start the server:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Quick Test

Health check:

```bash
curl http://127.0.0.1:8000/health
```

Upload an image to `/analyze`:

```bash
curl -X POST http://127.0.0.1:8000/analyze -F "image=@sample.jpg"
```
