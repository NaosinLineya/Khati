"""Pydantic schemas for the Khati backend API."""

from typing import Literal

from pydantic import BaseModel, Field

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
    date_text_raw: str | None = None
    bsti_mark_seen: bool
    confidence: float = Field(ge=0.0, le=1.0)


class AnalyzeResponse(BaseModel):
    """Response schema for POST /analyze."""

    extracted: ExtractedLabel
    verdict: VerdictType
    reasons: list[str]
