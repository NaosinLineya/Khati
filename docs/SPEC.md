# Khati: Project Spec

Built for Aethermind by BRAC University (Round 1). Deadline: Dec 5, 2026, 11:59 PM BST.

## One-line pitch
We help Bangladeshi consumers check fake and expired FMCG products (oil, spices,
baby food, cosmetics) by photographing the label, and we map community reports
of suspicious products.

## Scope (MVP only)
IN:
1. Upload or take 1 to 5 photos of a product (front, batch/dates side, BSTI side, other).
2. A vision API extracts: product name, category, batch number, MFG date, EXP date,
   BSTI mark seen (yes/no), and confidence. All output is in English with
   Western digits.
3. A rule engine returns a verdict (EXPIRED, SUSPICIOUS, LOOKS_OK, UNREADABLE)
   with a list of reasons.
4. "Is this correct?" step: the user can correct the batch number and dates;
   the verdict is recalculated by the backend rule engine (POST /evaluate).
5. Batch alert: if the scanned batch number matches community reports, show a banner.
6. Community report form (product name, optional batch number, issue type,
   location, optional note). No photo upload in the MVP.
7. Hotspot map and list of reports. Demo reports use fictional brands and are
   always marked is_demo=true.

OUT (phase 2, say so openly in README and pitch):
- True counterfeit detection (needs brand data we do not have).
- Verifying that a BSTI certification number is real (we only check presence).
- Barcode check-digit validation.
- QR verification and brand analytics dashboards.
- User accounts, login and report moderation.
- Bengali-language interface.

## Architecture
Frontend (React + Vite, Vercel)
  -> Backend API (Python FastAPI, Render)
       - /analyze: images -> Gemini vision API -> structured JSON -> rule engine
       - /evaluate: corrected fields -> rule engine
       - /reports: community reports (SQLite)
  -> Map: Leaflet + OpenStreetMap (no API key)

## Repo structure
frontend/   web app
backend/    FastAPI app, rule engine, tests
docs/       SPEC.md, AGENT_PROMPTS.md, lean canvas, screenshots

## API contract

POST /analyze (multipart form, repeated field "images", 1 to 5 files)
Limits: max 5 files, max 5 MB per file, max 15 MB total, images only.
Fields found on any photo are merged into one result. If photos disagree on a
value, return the most legible one, lower the confidence, and add a reason
noting the conflict.
Errors: 400 for no files, more than 5 files, a non-image file, or a file or
total over the size limit; 502 for a Gemini error; 504 for a timeout.
Response 200:
{
  "extracted": {
    "product_name": string | null,
    "category": "oil" | "spice" | "baby_food" | "cosmetic" | "other" | null,
    "batch_no": string | null,          (batch code only, never a date)
    "mfg_date": "YYYY-MM-DD" | "YYYY-MM" | null,
    "exp_date": "YYYY-MM-DD" | "YYYY-MM" | null,
    "bsti_mark_seen": boolean,
    "confidence": number (0 to 1),
    "date_text_raw": string | null      (optional: stamp text as read, in English)
  },
  "verdict": "EXPIRED" | "SUSPICIOUS" | "LOOKS_OK" | "UNREADABLE",
  "reasons": [string]
}

POST /evaluate (JSON)
Body: {"extracted": { same shape as above }}
Response 200: {"verdict": ..., "reasons": [string]}
Errors: 422 for invalid shapes or unparseable dates.

GET /reports -> [{id, product_name, batch_no, issue_type, lat, lng, note,
                  created_at, is_demo}]  (newest first)
  Optional filter: GET /reports?batch_no=ABC123  (case-insensitive, exact)
POST /reports (JSON) -> created report, status 201
  Required: product_name (1-120 chars), issue_type, lat (-90..90), lng (-180..180)
  Optional: batch_no (max 50 chars), note (max 500 chars)
  issue_type: expired | counterfeit_suspected | adulterated | no_batch_info | other
  Errors: 422 for invalid input
GET /health -> {"status": "ok"}

## Rule engine (backend/app/rules.py)
Inputs: the "extracted" object plus today's date (an argument, so tests control it).
Rules, applied in order, collecting reasons:
1. If confidence < 0.4 or both dates are null -> UNREADABLE.
2. If exp_date < today -> EXPIRED.
3. If exp_date < mfg_date -> SUSPICIOUS ("expiry before manufacture").
   Rules that need mfg_date are skipped silently when mfg_date is null.
4. If shelf life (exp minus mfg) is outside a plausible range for the category
   (e.g. oil 6-36 months, baby food 6-30 months) -> SUSPICIOUS.
5. If batch_no is null -> SUSPICIOUS ("no batch number found").
6. If bsti_mark_seen is false, add an informational note to reasons only
   (e.g. "No BSTI mark visible; imported products may not carry one").
   This never changes the verdict by itself.
7. Otherwise LOOKS_OK.
Verdict priority: EXPIRED > SUSPICIOUS > UNREADABLE > LOOKS_OK.
Month-only dates count as the last day of that month for expiry.
Date parsing must handle: YYYY-MM-DD, YYYY-MM, 12/2026, DEC 2026, 12-12-26,
12.12.2026. Unparseable dates are treated as null and must never crash.

## Wording rules (frontend and backend)
- Never say a product is "safe" or "genuine". LOOKS_OK means "no problems found
  on the label".
- Always show the limitations note next to a result.

## Demo data rules
- Demo reports must use fictional brand names, never real companies.
- Demo reports always have is_demo=true and the UI shows a "Demo" tag.

## Rules for any agent working on this repo
- Build ONLY what is requested. No extra features.
- Only modify files inside the folder named in the task.
- Never hardcode API keys. Use environment variables loaded from .env.
  .env is git-ignored. Provide .env.example with placeholder values only.
- GEMINI_API_KEY and GEMINI_MODEL are read from environment variables.
- Never print or log secrets.
- Every function in the rule engine needs pytest tests.
- Keep dependencies minimal and listed in requirements.txt / package.json.
- Do not run long-running commands (servers, hanging test runs) and do not wait
  on them; the human runs and tests the code.
- Show the list of changed files and how to run it after each task.
- Do not claim anything is "verified" that was not actually run.

## Honest limitations (must appear in README and pitch)
- Detection is based on label text only. We cannot confirm a product is genuine.
- BSTI check is presence only; imported products may legitimately lack it.
- Vision reading can be wrong on blurry, sideways or curved labels, which is
  why the app shows what it read and lets the user correct it.
- Reports are not verified or moderated in this prototype.
- Brand data integration is phase 2.

## AI tools and APIs used (must be disclosed in README)
- Gemini vision API (model set by GEMINI_MODEL) for label text extraction.
- Antigravity (AI coding agent) used to generate most of the code.
- Claude (Anthropic AI assistant) used for planning, prompt writing and review.
(Edit this list so it matches what the team really used.)