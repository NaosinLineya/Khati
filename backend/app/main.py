"""Khati backend API (Milestone M1 skeleton)."""

from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv()

LOCAL_FRONTEND_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

CategoryType = Literal["oil", "spice", "baby_food", "cosmetic", "other"]
VerdictType = Literal["EXPIRED", "SUSPICIOUS", "LOOKS_OK", "UNREADABLE"]


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: Literal["ok"]


class ExtractedLabel(BaseModel):
    """Structured label fields extracted from a product photo."""

    product_name: str | None = None
    category: CategoryType | None = None
    batch_no: str | None = None
    mfg_date: str | None = None
    exp_date: str | None = None
    bsti_mark_seen: bool
    confidence: float = Field(ge=0.0, le=1.0)


class AnalyzeResponse(BaseModel):
    """Response schema for POST /analyze."""

    extracted: ExtractedLabel
    verdict: VerdictType
    reasons: list[str]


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
    """Accept an uploaded product label image and return a placeholder analysis."""
    await image.read()
    await image.close()

    return AnalyzeResponse(
        extracted=ExtractedLabel(
            product_name="Sample Mustard Oil 500ml",
            category="oil",
            batch_no="BATCH-001",
            mfg_date="2026-01-15",
            exp_date="2027-01-15",
            bsti_mark_seen=True,
            confidence=0.95,
        ),
        verdict="LOOKS_OK",
        reasons=["Placeholder response (vision extraction and rule engine not yet wired)."],
    )
