# Khati Frontend

Consumer-safety interface for reading product labels and sharing public community reports in Bangladesh. Built with React, Vite, React Router, Leaflet / OpenStreetMap, and Lucide icons.

## Run locally

From this directory:

```bash
npm install
cp .env.example .env
npm run dev
```

The Vite server prints its local URL when it starts. Run the FastAPI backend separately; the frontend expects it at `http://127.0.0.1:8000` by default.

## Environment

Set `VITE_API_URL` to the backend origin, without an endpoint path. For example:

```env
VITE_API_URL=http://127.0.0.1:8000
```

See `.env.example` for the local default. Vite exposes `VITE_` variables in the browser, so do not put secrets in them.

## Build and deploy

```bash
npm run build
npm run preview
```

For Vercel, import the repository and set the project root to `frontend`. Use `npm install` as the install command and `npm run build` as the build command; Vite's output directory is `dist`. Set `VITE_API_URL` in the Vercel project environment variables. `vercel.json` rewrites app routes to `index.html` for SPA navigation. The API must allow requests from the deployed frontend origin.

## Limits and honest limitations

Khati checks label text only and cannot confirm that a product is genuine. The BSTI check detects presence only; imported products may legitimately lack a BSTI mark. Vision reading can be wrong on blurry, sideways, or curved labels, so the app shows its reading and lets people correct batch and date details. Community reports are public and are not verified or moderated in this prototype. Brand data integration, real certification verification, barcodes, QR checks, accounts, moderation, analytics, and Bengali-language support are phase 2.

The interface is English-only. Label reading uses the backend's configured Gemini vision model; API credentials belong only in the backend environment, never in this frontend.

## AI tools and APIs

The backend uses the Gemini vision API for label text extraction, with the model selected by its environment configuration. GitHub Copilot assisted with frontend implementation. No AI API key is used by this frontend.