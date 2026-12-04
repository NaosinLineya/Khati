# Khati: Project Spec

Built for Aethermind by BRAC University (Round 1). Deadline: Dec 5, 2026, 11:59 PM BST.

## One-line pitch
We help Bangladeshi consumers check fake and expired FMCG products (oil, spices,
baby food, cosmetics) by photographing the label, and we map community reports
of suspicious products.

## Scope (MVP only)
IN:
1. Upload or take 1 to 5 photos of a product (front, batch/dates side, BSTI side, other).
2. A vision API extracts: batch number, MFG date, EXP date, BSTI mark seen (yes/no),
   product category, and confidence.
3. A rule engine returns a verdict (EXPIRED, SUSPICIOUS, LOOKS_OK, UNREADABLE)
   with a list of reasons.
4. Community report form (product name, issue type, location, optional photo).
5. Hotspot map of reports, with 10-15 seeded demo reports.

OUT (phase 2, say so openly in README and pitch):
- True counterfeit detection (needs brand data we do not have).
- Verifying that a BSTI certification number is real (we only check presence).
- QR verification and brand analytics dashboards.
- User accounts and login.

## Architecture
Frontend (React + Vite, Vercel)
  -> Backend API (Python FastAPI, Render)
       - /analyze: image -> vision API -> structured JSON -> rule engine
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
    "batch_no": string | null,
    "mfg_date": "YYYY-MM-DD" | "YYYY-MM" | null,
    "exp_date": "YYYY-MM-DD" | "YYYY-MM" | null,
    "bsti_mark_seen": boolean,
    "confidence": number (0 to 1)
  },
  "verdict": "EXPIRED" | "SUSPICIOUS" | "LOOKS_OK" | "UNREADABLE",
  "reasons": [string]
}

GET /reports -> [{id, product_name, batch_no, issue_type, lat, lng, note,
                  created_at, is_demo}]  (newest first)
  Optional filter: GET /reports?batch_no=ABC123
POST /reports (JSON) -> created report
  Required: product_name, issue_type, lat, lng
  Optional: batch_no (max 50 chars), note (max 500 chars)
  issue_type: expired | counterfeit_suspected | adulterated | no_batch_info | other
  Errors: 422 for invalid input
GET /health -> {"status": "ok"}

## Rule engine (backend/app/rules.py)
Inputs: the "extracted" object plus today's date.
Rules, applied in order, collecting reasons:
1. If confidence < 0.4 or both dates are null -> UNREADABLE.
2. If exp_date < today -> EXPIRED.
3. If exp_date < mfg_date -> SUSPICIOUS ("expiry before manufacture").
4. If shelf life (exp minus mfg) is outside a plausible range for the category
   (e.g. oil 6-36 months, baby food 6-30 months) -> SUSPICIOUS.
5. If batch_no is null -> SUSPICIOUS ("no batch number found").
6. 6. If bsti_mark_seen is false, add an informational note to reasons only
   (e.g. "No BSTI mark visible; imported products may not carry one").
   This never changes the verdict by itself.
7. Otherwise LOOKS_OK.
Verdict priority: EXPIRED > SUSPICIOUS > UNREADABLE > LOOKS_OK.
Date parsing must handle formats like 12/2026, DEC 2026, 12-12-26, 12.12.2026.

## Rules for any agent working on this repo
- Build ONLY the milestone requested. No extra features.
- Never hardcode API keys. Use environment variables loaded from .env.
  .env is git-ignored. Provide .env.example with placeholder values only.
- GEMINI_API_KEY and GEMINI_MODEL are read from environment variables.
- Every function in the rule engine needs pytest tests.
- Keep dependencies minimal and listed in requirements.txt / package.json.
- Show the file list changed and how to run it after each milestone.
- Explain nothing as "verified" that was not actually run.

## Honest limitations (must appear in README and pitch)
- Detection is based on label text only. We cannot confirm a product is genuine.
- BSTI check is presence only.
- OCR/vision accuracy depends on photo quality.
- Brand data integration is phase 2.

## AI tools and APIs used (must be disclosed in README)
- Gemini vision API for label text extraction.
- AI coding agent(s) used to scaffold code: ___ (fill in the exact tool names).