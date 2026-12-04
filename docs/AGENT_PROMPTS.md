# Agent prompts (run in order, one at a time)

## M1: Backend skeleton
Read docs/SPEC.md. Build only milestone M1 in /backend: a FastAPI app with
GET /health and POST /analyze (accepts an image upload and returns placeholder
JSON matching the API contract). Add requirements.txt, .env.example, CORS
enabled for local frontend, and a short backend/README with run instructions.
Do not build anything else. Tell me exactly how to run and test it.

## M2: Vision extraction
Read docs/SPEC.md. Build only M2: make POST /analyze send the uploaded image
to the Gemini vision API (key and model from environment variables) and parse
a strict JSON response into the "extracted" object. Handle API errors, invalid
JSON, and non-image uploads with clear HTTP errors. Add a script
backend/scripts/try_image.py that takes an image path and prints the result.
Do not touch the rule engine yet.

## M3: Rule engine and tests
Read docs/SPEC.md. Build only M3: backend/app/rules.py implementing the rule
engine exactly as specified, with robust date parsing, and wire it into
/analyze to produce verdict and reasons. Write pytest tests in backend/tests/
covering: expired, expiry before manufacture, implausible shelf life, missing
batch, missing BSTI, low confidence, and each date format. Run the tests and
show me the results.

## M4: Community reports API
Read docs/SPEC.md. Build only M4: SQLite-backed GET /reports and POST /reports
with input validation, plus a seed script that inserts 12 realistic demo
reports around Dhaka, Chattogram, and Sylhet (clearly marked as demo data).
Add tests for both endpoints.

## M5: Frontend
Read docs/SPEC.md. Build only M5 in /frontend (React + Vite, mobile-first,
simple clean design): three screens: (1) Scan: image upload/camera capture,
loading state, result card with verdict color, extracted fields, and reasons;
(2) Report: form posting to /reports; (3) Map: Leaflet + OpenStreetMap showing
report pins with popups. The API base URL comes from VITE_API_URL. Show a
clear "limitations" note on the scan result. Do not add login.

## M6: Deployment
Read docs/SPEC.md. Prepare deployment only: backend for Render (start command,
requirements, environment variables list) and frontend for Vercel (build
settings, VITE_API_URL). Update CORS to allow the deployed frontend origin.
Give me a step-by-step checklist I can follow in the Render and Vercel
dashboards. Do not put any secret values in the repo.

## M7: README polish
Read docs/SPEC.md. Update the root README.md: problem, SDG, solution, live demo
link placeholder, screenshots placeholder, how to run locally (backend and
frontend), environment variables, limitations, roadmap (phase 2), license, and
an honest "AI Tools & APIs Used" section. Keep it concise and accurate to what
actually exists in the repo.