# Khati Backend

FastAPI backend for Khati: multi-image Gemini vision label extraction and rule engine evaluation.

## Endpoints

- `GET /health` — returns `{"status": "ok"}`
- `POST /analyze` — accepts 1 to 5 image files in a repeated multipart form field named `images` (max 5 files, max 5 MB per file, max 15 MB total, images only), sends all photos to Gemini in a single request (35s timeout), merges extracted fields, runs the rule engine, and returns `extracted`, `verdict`, and `reasons` (including any cross-photo conflict notes).
  - `400`: no files, more than 5 files, file over 5 MB, total over 15 MB, or non-image file
  - `502`: Gemini API or invalid model response error
  - `504`: Gemini request timed out after 35 seconds
- `GET /reports` — returns SQLite-backed community reports newest first (`id`, `product_name`, `batch_no`, `issue_type`, `lat`, `lng`, `note`, `created_at`, `is_demo`). Supports optional `?batch_no=...` exact case-insensitive filter.
- `POST /reports` — validates and stores a community report (`product_name`, `issue_type`, `lat`, `lng`, optional `batch_no` and `note`), returning `201` with the created record (`422` on invalid input).

Interactive API docs are available at `http://127.0.0.1:8000/docs` while running.

## Setup & Run (Local)

From the `backend/` directory:

```bash
python -m venv .venv
```

Activate the virtual environment:
- Windows (PowerShell): `.\.venv\Scripts\Activate.ps1`
- macOS / Linux: `source .venv/bin/activate`

Install dependencies and configure `.env` with `GEMINI_API_KEY`, `GEMINI_MODEL`, and optional `DATABASE_PATH` (defaults to `backend/data/khati.db`):

```bash
pip install -r requirements.txt
cp .env.example .env
```

Optionally seed (or refresh) 12 fictional demo community reports:

```bash
python scripts/seed_demo.py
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

Upload 1 to 5 images to `/analyze`:

```bash
curl -X POST http://127.0.0.1:8000/analyze \
  -F "images=@front.jpg" \
  -F "images=@batch.jpg"
```

Run the CLI helper directly on one or more image files:

```bash
python scripts/try_image.py path/to/front.jpg path/to/batch.jpg
```

Create and list community reports:

```bash
curl -X POST http://127.0.0.1:8000/reports \
  -H "Content-Type: application/json" \
  -d '{"product_name":"Sunrise Mustard Oil 500ml","batch_no":"DEMO-B042","issue_type":"counterfeit_suspected","lat":23.7515,"lng":90.3928,"note":"Blurry seal"}'

curl "http://127.0.0.1:8000/reports?batch_no=demo-b042"
```

## Running Tests

From the `backend/` directory (with dev dependencies installed):

```bash
pip install -r requirements-dev.txt
pytest
```
