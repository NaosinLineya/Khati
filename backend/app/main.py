"""Khati backend API (Milestone M2: Gemini vision label extraction)."""

from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.schemas import (
    AnalyzeResponse,
    CategoryType,
    ExtractedLabel,
    HealthResponse,
    VerdictType,
)
from app.vision import (
    InvalidImageError,
    InvalidVisionResponseError,
    MissingApiKeyError,
    VisionModelError,
    extract_label_from_image_bytes,
)

load_dotenv(dotenv_path=Path(__file__).resolve().parents[1] / ".env", override=False)

LOCAL_FRONTEND_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

app = FastAPI(title="Khati API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=LOCAL_FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Return service health status."""
    return HealthResponse(status="ok")


@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze(image: UploadFile = File(...)) -> AnalyzeResponse:
    """Accept an uploaded product label image, extract fields via Gemini, and return analysis."""
    try:
        image_bytes = await image.read()
    finally:
        await image.close()

    try:
        extracted = await extract_label_from_image_bytes(
            image_bytes=image_bytes,
            declared_content_type=image.content_type,
        )
    except InvalidImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MissingApiKeyError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except (VisionModelError, InvalidVisionResponseError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return AnalyzeResponse(
        extracted=extracted,
        verdict="LOOKS_OK",
        reasons=["Placeholder response (rule engine not yet wired)."],
    )
