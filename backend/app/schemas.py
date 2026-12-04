"""Pydantic schemas for the Khati backend API."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

CategoryType = Literal["oil", "spice", "baby_food", "cosmetic", "other"]
VerdictType = Literal["EXPIRED", "SUSPICIOUS", "LOOKS_OK", "UNREADABLE"]
IssueType = Literal[
    "expired",
    "counterfeit_suspected",
    "adulterated",
    "no_batch_info",
    "other",
]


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


class ReportCreate(BaseModel):
    """Request schema for POST /reports."""

    product_name: str
    batch_no: str | None = None
    issue_type: IssueType
    lat: float = Field(ge=-90.0, le=90.0, allow_inf_nan=False)
    lng: float = Field(ge=-180.0, le=180.0, allow_inf_nan=False)
    note: str | None = None

    @field_validator("product_name")
    @classmethod
    def validate_product_name(cls, value: str) -> str:
        """Trim product_name and enforce 1..120 character length."""
        stripped = value.strip()
        if not stripped or len(stripped) > 120:
            raise ValueError("product_name must be between 1 and 120 characters.")
        return stripped

    @field_validator("batch_no")
    @classmethod
    def validate_batch_no(cls, value: str | None) -> str | None:
        """Normalize blank batch_no to None and enforce max 50 characters."""
        return _normalize_optional_text(value, "batch_no", max_length=50)

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: str | None) -> str | None:
        """Normalize blank note to None and enforce max 500 characters."""
        return _normalize_optional_text(value, "note", max_length=500)

    @field_validator("lat", "lng", mode="before")
    @classmethod
    def reject_boolean_coords(cls, value: object) -> object:
        """Reject boolean values that Python/Pydantic would coerce to 0.0 or 1.0."""
        if isinstance(value, bool):
            raise ValueError("Coordinate must be a number, not a boolean.")
        return value


class ReportResponse(BaseModel):
    """Response schema for community report records."""

    id: int
    product_name: str
    batch_no: str | None = None
    issue_type: IssueType
    lat: float
    lng: float
    note: str | None = None
    created_at: str
    is_demo: bool


def _normalize_optional_text(
    value: str | None,
    field_name: str,
    *,
    max_length: int,
) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    if len(stripped) > max_length:
        raise ValueError(f"{field_name} must be at most {max_length} characters.")
    return stripped
