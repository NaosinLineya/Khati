# Agent prompts (what we actually ran, in order)

Rules: one prompt per new conversation, always start with "Read docs/SPEC.md",
only modify the named folder, and run pytest and the server yourself.

## M1: Backend skeleton (done)
Read docs/SPEC.md. Build only milestone M1 in /backend: a FastAPI app with
GET /health and POST /analyze (accepts an image upload and returns placeholder
JSON matching the API contract). Add requirements.txt, .env.example, CORS
enabled for local frontend, and a short backend/README with run instructions.
Only modify files inside /backend. Do not build anything else.

## M2: Gemini vision extraction (done)
Read docs/SPEC.md. Build only M2: make POST /analyze send the image to the
Gemini vision API (GEMINI_API_KEY and GEMINI_MODEL from environment variables)
and parse strict JSON into the "extracted" object (null for anything not
visible). Strip markdown fences before parsing. Clear HTTP errors for
non-image uploads, missing key, model errors and invalid JSON. Add
backend/scripts/try_image.py. Never log the API key. Only modify /backend.

## M3: Rule engine and tests (done)
Read docs/SPEC.md. Build only M3: backend/app/rules.py exactly as specified
(including the BSTI note-only rule and silent skipping when mfg_date is null),
robust date parsing, wired into /analyze. "today" is a function argument.
Write pytest tests for every rule and every date format. Only modify /backend.

## M3b: Multiple photos (done)
Make POST /analyze accept 1 to 5 images in the repeated field "images", merged
into one result by a single Gemini request; limits 5 files, 5 MB each, 15 MB
total; 35-second timeout (504), model errors 502; conflicts lower confidence
and add a reason. Keep the rule engine unchanged. Only modify /backend.

## M3c: Extraction prompt fixes (done)
Improve the Gemini prompt in vision.py: handle rotated text, convert Bengali
digits, recognise Bengali and English date labels (including abbreviations),
treat the last two digits of DD/MM/YY as the year, enforce earlier date =
manufacture date, return null instead of guessing, confidence below 0.6 when
digits are blurry, English-only output, batch_no is a batch code and never a
date, optional date_text_raw. Only modify /backend.

## M4: Community reports API (done)
SQLite-backed GET /reports (newest first, optional case-insensitive batch_no
filter) and POST /reports with validation (see SPEC), parameterized SQL only,
DATABASE_PATH env variable, seed script with 12 idempotent demo reports using
FICTIONAL brands (3 share batch_no DEMO-B042), tests with a temporary
database. Only modify /backend.

## M4b: POST /evaluate (new)
Read docs/SPEC.md and backend/app/rules.py. Add POST /evaluate that accepts
{"extracted": {...}} and returns {"verdict", "reasons"} using the existing rule
engine with today's date. Validate input (422), keep CORS, add pytest tests.
Do not change rules.py behavior or /analyze. Only modify /backend and
docs/SPEC.md.

## M5: Frontend
Read docs/SPEC.md and backend/README.md first. Build the complete frontend in
/frontend for "Khati", a consumer-safety web app for Bangladesh: people
photograph a product's label (up to 5 photos), the backend reads the batch
number and dates, a rule engine returns a verdict, and a community reports
map shows suspicious-product hotspots. Make it polished, mobile-first and
demo-ready, not a bare prototype.

STACK
React + Vite, react-router-dom, react-leaflet + leaflet (OpenStreetMap tiles,
no API key), lucide-react for icons. Plain CSS (CSS variables) or Tailwind,
your choice, but keep dependencies minimal. English only. API base URL from
VITE_API_URL (default http://127.0.0.1:8000). Add frontend/.env.example. No
secrets, no localStorage needed. Add vercel.json with a rewrite so all routes
serve index.html (SPA routing). Use CircleMarker for map pins (avoids the
Vite default-icon bug) and import leaflet's CSS.

BACKEND API (do not change it)
- POST /analyze: multipart, repeated field "images", 1 to 5 files, max 5 MB
  each, 15 MB total. Returns {extracted:{product_name, category, batch_no,
  mfg_date, exp_date, bsti_mark_seen, confidence, date_text_raw?}, verdict:
  EXPIRED|SUSPICIOUS|LOOKS_OK|UNREADABLE, reasons:[string]}. Dates are
  YYYY-MM-DD or YYYY-MM or null. Errors: 400, 502, 504.
- POST /evaluate: JSON {extracted:{...}} returns {verdict, reasons}.
- GET /reports (optional ?batch_no=) returns [{id, product_name, batch_no,
  issue_type, lat, lng, note, created_at, is_demo}] newest first.
- POST /reports JSON {product_name, batch_no?, issue_type, lat, lng, note?};
  issue_type is one of expired, counterfeit_suspected, adulterated,
  no_batch_info, other. 201 on success, 422 on invalid input.
- GET /health.

PAGES AND NAVIGATION
Bottom tab bar on mobile, top nav on desktop: Scan, Report, Map. A short
landing/hero section on Scan explains what Khati does in two lines.

1) SCAN PAGE
- Guided photo slots: "Front of product", "Batch / date side", "BSTI /
  certification side", "Other side (optional)". Each slot opens the camera
  (input accept="image/*" capture="environment") or file picker, shows a
  thumbnail with a remove button, and a hint line of what to capture. Allow
  up to 5 photos total; at least 1 required.
- Before upload, resize every image client-side with canvas to max 1600 px on
  the long side, JPEG quality 0.8. Block files that are not images or are
  still over 5 MB after resize, with a clear message.
- "Check product" button: disabled until at least 1 photo; shows a loading
  state with progress text. If the request takes more than 6 seconds, show
  "Waking up the server, this can take up to a minute on first use". Client
  timeout 90 seconds.
- Result card: big verdict badge with icon and color (LOOKS_OK green wording
  "No problems found on the label", SUSPICIOUS amber, EXPIRED red,
  UNREADABLE gray "Couldn't read the label clearly"). Never use the words
  "safe" or "genuine". Below it: labeled fields (Product, Category, Batch no.,
  Manufactured, Expires, BSTI mark seen) showing "Not found" for null, dates
  formatted like "24 May 2027" (handle YYYY-MM as "May 2027"), a Reasons list,
  and a "Reading confidence" indicator; if confidence is below 0.7 show a
  warning "Some text was hard to read, please check the details."
- "Is this correct?" block: [Yes, looks right] and [Edit details]. Edit
  details lets the user change batch no., manufactured and expiry dates
  (date inputs; allow month-only), then calls POST /evaluate and updates the
  verdict and reasons in place, marking them "Updated with your corrections".
- Batch alert: if batch_no is present, call GET /reports?batch_no=<batch>.
  If matches exist, show a prominent banner: "This batch was reported N times
  by the community" with the issue types and a link to the Map. Mark matches
  that are demo data with a "Demo" tag. No matches: show nothing.
- Always show a limitations note under the result: "Khati checks label text
  only. It cannot confirm a product is genuine. If in doubt, don't use it and
  report it."
- Buttons: "Report this product" (navigates to the Report page with
  product_name and batch_no prefilled) and "Scan another".
- Error handling with friendly messages and a Retry button for: network
  failure, 400 (explain the limit that was broken), 502 ("The reading service
  had a problem, try again"), 504 ("Took too long, try again with clearer or
  fewer photos").

2) REPORT PAGE
- Form: product name (required), batch no. (optional), issue type (select with
  readable labels: Expired, Suspected counterfeit, Adulterated / bad quality,
  No batch info on label, Other), note (optional, 500-char counter), and
  location: a "Use my current location" button (browser geolocation, handle
  denial) plus a small Leaflet map where the user can tap to set or adjust the
  pin; default center Dhaka (23.8103, 90.4125). Show the chosen coordinates.
- Client-side validation matching the backend rules; show field errors; map
  422 responses to readable messages. Disable submit while sending.
- Success state: "Thank you, your report was added" with buttons "View on map"
  and "Report another". Accept prefilled values from router state.
- Short privacy note: reports are public, don't include personal details.

3) MAP PAGE
- Full-width Leaflet map of all reports, centered on Bangladesh, pins colored
  by issue type with a legend. Popup per pin: product, batch, issue type,
  note, date (e.g. "3 Dec 2026"), and a "Demo data" tag when is_demo is true.
- Filter chips by issue type and a text search by batch no. or product.
- Below the map, a scrollable list of the same reports (newest first); tapping
  a list item pans the map to its pin.
- Empty, loading (skeleton) and error states.
- A small banner: "Demo data is shown for illustration. Real community
  reports appear alongside it."

DESIGN
Clean, trustworthy, modern: soft teal/green primary, white cards with subtle
shadow, rounded corners, generous spacing, readable system font stack, large
tap targets (min 44 px), visible focus states, sufficient color contrast,
semantic HTML with labels and aria attributes. Subtle transitions only. Must
look good at 360 px width and on desktop. A small header with the Khati name
and a shield/check icon; a footer line "Built for Aethermind by BRAC
University" and a link to the GitHub repo.

CODE QUALITY
Organized structure: src/api.js (all fetch calls, one place for base URL and
error mapping), src/pages, src/components, src/utils (date formatting, image
resize, issue-type labels). No dead code, no console errors. Write
frontend/README.md with how to run (npm install, npm run dev), env variables,
and how to build and deploy on Vercel.

RULES
Only modify files inside /frontend. Do not change the backend or docs. Do not
run the dev server or any long-running command and do not wait on tests; I
will run it myself. At the end, list the files created and give me the exact
commands to run it.

## M6: Deployment
Prepare deployment only: backend for Render (start command, requirements,
environment variables list, run the seed script on start if the database is
empty) and frontend for Vercel (build settings, VITE_API_URL). Update CORS to
allow the deployed frontend origin through an environment variable. Give a
step-by-step dashboard checklist. No secret values in the repo.

## M7: README polish
Update the root README.md: problem, SDG, solution, live demo link, screenshots,
how to run locally (backend and frontend), environment variables, honest
limitations, roadmap (phase 2), license, and an honest "AI Tools & APIs Used"
section matching docs/SPEC.md. Keep it accurate to what exists in the repo.