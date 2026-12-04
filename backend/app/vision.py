"""Gemini vision integration for extracting product label fields."""

import asyncio
import json
import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import ValidationError

from app.schemas import ExtractedLabel

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"

EXTRACTION_PROMPT = """You are inspecting a photo of an FMCG product label (e.g., cooking oil, spice, baby food, cosmetic, or packaged consumer goods).
Extract the visible label information and return STRICT JSON ONLY — no markdown fences, no commentary, no extra keys.

Return a single JSON object with these exact keys:
{
  "product_name": string or null,
  "category": "oil" | "spice" | "baby_food" | "cosmetic" | "other" | null,
  "batch_no": string or null,
  "mfg_date": string or null,
  "exp_date": string or null,
  "bsti_mark_seen": boolean,
  "confidence": number
}

Rules:
- Use null for any field that is not visible or cannot be read. Do not guess or invent values.
- For mfg_date and exp_date, format as "YYYY-MM-DD" if day is visible, or "YYYY-MM" if only month and year are visible.
- Set bsti_mark_seen to true if a BSTI certification mark/logo or "BSTI" text is visible on the label, otherwise false.
- Set confidence to a number between 0.0 and 1.0 reflecting how clearly the label text can be read.
"""


class VisionError(Exception):
    """Base error for vision extraction failures."""


class InvalidImageError(VisionError):
    """Raised when the uploaded or provided file is not a supported image."""


class MissingApiKeyError(VisionError):
    """Raised when GEMINI_API_KEY is missing or unconfigured."""


class VisionModelError(VisionError):
    """Raised when the Gemini API call fails."""


class InvalidVisionResponseError(VisionError):
    """Raised when Gemini output is not valid JSON matching ExtractedLabel."""


def _load_env() -> None:
    """Load environment variables from backend/.env without overriding existing env vars."""
    load_dotenv(dotenv_path=BACKEND_DIR / ".env", override=False)


def _redact_secret(message: str, secret: str | None) -> str:
    """Ensure API key material never appears in error messages or logs."""
    if secret and secret in message:
        return message.replace(secret, "[REDACTED]")
    return message


def detect_image_mime_type(
    image_bytes: bytes,
    declared_content_type: str | None = None,
) -> str:
    """Validate image bytes and return the detected image MIME type.

    Raises InvalidImageError if the payload is empty, has a non-image content type,
    or does not match a known raster image signature.
    """
    if declared_content_type:
        normalized_ct = declared_content_type.split(";", 1)[0].strip().lower()
        if (
            normalized_ct
            and normalized_ct != "application/octet-stream"
            and not normalized_ct.startswith("image/")
        ):
            raise InvalidImageError(
                f"Uploaded file must be an image (received content-type '{normalized_ct}')."
            )

    if not image_bytes:
        raise InvalidImageError("Uploaded image file is empty.")

    if image_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image_bytes[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if len(image_bytes) >= 12 and image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    if image_bytes.startswith(b"BM"):
        return "image/bmp"
    if len(image_bytes) >= 12 and image_bytes[4:8] == b"ftyp":
        brand = image_bytes[8:12]
        if brand in (b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"):
            return "image/heic"
        if brand in (b"avif", b"avis"):
            return "image/avif"

    raise InvalidImageError(
        "Uploaded file does not appear to be a valid image (supported: JPEG, PNG, WebP, GIF, BMP, HEIC, AVIF)."
    )


def strip_markdown_fences(raw_text: str) -> str:
    """Remove surrounding markdown code fences (e.g., ```json ... ```) from model output."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", cleaned, count=1)
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()
    return cleaned


def parse_extracted_label(raw_text: str) -> ExtractedLabel:
    """Strip markdown fences, parse JSON, and validate against ExtractedLabel."""
    if not raw_text or not raw_text.strip():
        raise InvalidVisionResponseError("Gemini returned an empty response.")

    cleaned = strip_markdown_fences(raw_text)
    try:
        payload: Any = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise InvalidVisionResponseError(
            f"Gemini returned invalid JSON: {exc.msg}."
        ) from exc

    if not isinstance(payload, dict):
        raise InvalidVisionResponseError("Gemini JSON response must be an object.")

    if payload.get("bsti_mark_seen") is None and "bsti_mark_seen" in payload:
        payload["bsti_mark_seen"] = False

    if isinstance(payload.get("category"), str):
        payload["category"] = payload["category"].strip().lower()

    try:
        return ExtractedLabel.model_validate(payload)
    except ValidationError as exc:
        raise InvalidVisionResponseError(
            f"Gemini JSON failed schema validation: {exc.errors()[0]['msg']}."
        ) from exc


def get_gemini_config() -> tuple[str, str]:
    """Read GEMINI_API_KEY and GEMINI_MODEL from environment variables."""
    _load_env()
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise MissingApiKeyError("GEMINI_API_KEY is missing or not configured.")

    model = (os.getenv("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL
    return api_key, model


def _build_request(
    image_bytes: bytes,
    mime_type: str,
) -> tuple[list[types.Part | str], types.GenerateContentConfig]:
    """Construct multimodal prompt contents and generation config."""
    contents: list[types.Part | str] = [
        types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
        EXTRACTION_PROMPT,
    ]
    config = types.GenerateContentConfig(
        temperature=0.1,
        response_mime_type="application/json",
    )
    return contents, config


async def extract_label_from_image_bytes(
    image_bytes: bytes,
    declared_content_type: str | None = None,
) -> ExtractedLabel:
    """Validate image bytes, call Gemini vision asynchronously, and return ExtractedLabel."""
    mime_type = detect_image_mime_type(image_bytes, declared_content_type)
    api_key, model = get_gemini_config()
    contents, config = _build_request(image_bytes, mime_type)

    try:
        async with genai.Client(api_key=api_key).aio as aclient:
            response = await aclient.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
    except genai_errors.APIError as exc:
        safe_msg = _redact_secret(str(exc), api_key)
        raise VisionModelError(f"Gemini vision API error: {safe_msg}") from exc
    except Exception as exc:
        safe_msg = _redact_secret(str(exc), api_key)
        raise VisionModelError(f"Failed to call Gemini vision API: {safe_msg}") from exc

    return parse_extracted_label(response.text or "")


def extract_label_from_image_file(image_path: str | Path) -> ExtractedLabel:
    """Synchronous helper to extract label fields from a local image file."""
    path = Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(f"Image file not found: {path}")

    return asyncio.run(extract_label_from_image_bytes(path.read_bytes()))
