# Khati Backend

FastAPI backend for Khati (Milestone M2: Gemini vision label extraction).

## Endpoints

- `GET /health` — returns `{"status": "ok"}`
- `POST /analyze` — accepts a multipart form image upload (field name `image`), sends it to the Gemini vision API, and returns the extracted label fields plus placeholder `verdict` and `reasons` (rule engine is Milestone M3)

Interactive API docs are available at `http://127.0.0.1:8000/docs` while running.

## Setup & Run (Local)

From the `backend/` directory:

```bash
python -m venv .venv
```

Activate the virtual environment:
- Windows (PowerShell): `.\.venv\Scripts\Activate.ps1`
- macOS / Linux: `source .venv/bin/activate`

Install dependencies and configure `.env` with `GEMINI_API_KEY` and `GEMINI_MODEL`:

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

Run the CLI helper directly on an image file:

```bash
python scripts/try_image.py path/to/sample.jpg
```
