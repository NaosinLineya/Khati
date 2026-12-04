"""Gemini vision integration for extracting product label fields across multiple photos."""

import asyncio
import json
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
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

MAX_IMAGES = 5
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 15 * 1024 * 1024
GEMINI_TIMEOUT_SECONDS = 35.0

EXTRACTION_PROMPT = """You are inspecting 1 to 5 photos of the SAME FMCG product (for example, front label, batch/dates side, BSTI mark side, or close-up).
Combine information visible across all photos and return ONE merged STRICT JSON ONLY — no markdown fences, no commentary, no extra keys.

Return a single JSON object with these keys ("date_text_raw" is optional):
{
  "product_name": string or null,
  "category": "oil" | "spice" | "baby_food" | "cosmetic" | "other" | null,
  "batch_no": string or null,
  "mfg_date": string or null,
  "exp_date": string or null,
  "date_text_raw": string or null,
  "bsti_mark_seen": boolean,
  "confidence": number,
  "conflicts": [string]
}

Rules:
- Combine details across all photos (for example, batch_no and dates may appear on one photo while product_name or the BSTI mark appears on another).
- Use null for any field that is not visible or cannot be read on ANY of the photos. Do not guess or invent values.
- For mfg_date and exp_date, format as "YYYY-MM-DD" if day is visible, or "YYYY-MM" if only month and year are visible.
- Set bsti_mark_seen to true if a BSTI certification mark/logo or "BSTI" text is visible on ANY photo, otherwise false.
- If photos conflict on a field (for example, different batch numbers, dates, product names, or categories), choose the most legible value, lower confidence to reflect the disagreement, and add a concise reason to "conflicts" noting the conflict (e.g., "Conflicting exp_date across photos (2026-12 vs 2027-01); used most legible value."). If there are no conflicts, set "conflicts" to [].
- Set confidence to a number between 0.0 and 1.0 reflecting how clearly the label text can be read across the photos (lowered when photos conflict).

READING THE IMAGE
- Text may be rotated or sideways; mentally rotate it before reading.
- Bengali digits: ০=0 ১=1 ২=2 ৩=3 ৪=4 ৫=5 ৬=6 ৭=7 ৮=8 ৯=9. Convert them to normal digits.

DATE LABELS
- Treat these as mfg_date labels: উৎপাদন, উৎপাদনের তারিখ, উৎ, উঃ, উৎপা, Mfg, MFG, MFD, Mfd, Prod, Production, Manufactured.
- Treat these as exp_date labels: মেয়াদ, মেয়াদোত্তীর্ণ, মেয়াদ উত্তীর্ণ, মেঃ, মে, Exp, EXP, Expiry, Best Before, BB, Use By.
- Match each date to its label, not to its position on the page.
- Fallback when a label is unreadable or ambiguous: the manufacture date is always EARLIER than the expiry date. Assign the earlier date to mfg_date and the later date to exp_date, and lower confidence.

DATE FORMATS
- Bangladeshi labels often use DD/MM/YYYY, DD/MM/YY or MM/YYYY.
- Two-digit years: in formats like DD/MM/YY, DD-MM-YY or MM/YY, the last two digits are the YEAR. Convert them to 20YY. Never read a year as a day.
- Expiry is normally 6 to 36 months after manufacture. If your reading gives expiry before manufacture or a gap outside that range, re-read the digits before answering; if still unsure, return null and lower confidence.

UNCERTAINTY
- If a digit is unclear, return null for that field. Never guess a date.
- Confidence must be below 0.6 whenever any date digit is blurry.
- Optional field "date_text_raw": the exact stamp text you read, as printed, before converting it (or null if no date stamp text is visible). Return it in the response so the frontend can show it.
"""


@dataclass(frozen=True, slots=True)
class ImageInput:
    """Raw uploaded or local image payload with optional metadata."""

    data: bytes
    content_type: str | None = None
    filename: str | None = None


@dataclass(frozen=True, slots=True)
class VisionExtractionResult:
    """Merged extraction result plus any cross-photo conflict reasons."""

    extracted: ExtractedLabel
    conflicts: list[str]


class VisionError(Exception):
    """Base error for vision extraction failures."""


class InvalidImageError(VisionError):
    """Raised when uploaded or provided files violate image count, size, or format limits."""


class MissingApiKeyError(VisionError):
    """Raised when GEMINI_API_KEY is missing or unconfigured."""


class VisionModelError(VisionError):
    """Raised when the Gemini API call fails."""


class VisionTimeoutError(VisionError):
    """Raised when the Gemini API call exceeds the configured timeout."""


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
    *,
    label: str | None = None,
) -> str:
    """Validate image bytes and return the detected image MIME type.

    Raises InvalidImageError if the payload is empty, has a non-image content type,
    or does not match a known raster image signature.
    """
    subject = f"File {label}" if label else "Uploaded file"

    if declared_content_type:
        normalized_ct = declared_content_type.split(";", 1)[0].strip().lower()
        if (
            normalized_ct
            and normalized_ct != "application/octet-stream"
            and not normalized_ct.startswith("image/")
        ):
            raise InvalidImageError(
                f"{subject} must be an image (received content-type '{normalized_ct}')."
            )

    if not image_bytes:
        raise InvalidImageError(f"{subject} is empty.")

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
        f"{subject} does not appear to be a valid image "
        "(supported: JPEG, PNG, WebP, GIF, BMP, HEIC, AVIF)."
    )


def validate_images(images: Sequence[ImageInput]) -> list[tuple[bytes, str]]:
    """Validate image count, per-file/total sizes, and image signatures."""
    if not images:
        raise InvalidImageError("At least 1 image file is required.")
    if len(images) > MAX_IMAGES:
        raise InvalidImageError(
            f"At most {MAX_IMAGES} image files are allowed (received {len(images)})."
        )

    validated: list[tuple[bytes, str]] = []
    total_bytes = 0

    for idx, item in enumerate(images, start=1):
        label = f"'{item.filename}'" if item.filename else f"#{idx}"
        size = len(item.data)
        if size > MAX_FILE_BYTES:
            raise InvalidImageError(
                f"Image {label} exceeds the 5 MB per-file size limit."
            )
        total_bytes += size
        if total_bytes > MAX_TOTAL_BYTES:
            raise InvalidImageError("Total upload size exceeds the 15 MB limit.")

        mime_type = detect_image_mime_type(item.data, item.content_type, label=label)
        validated.append((item.data, mime_type))

    return validated


def strip_markdown_fences(raw_text: str) -> str:
    """Remove surrounding markdown code fences (e.g., ```json ... ```) from model output."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", cleaned, count=1)
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()
    return cleaned


def parse_vision_response(raw_text: str) -> VisionExtractionResult:
    """Strip markdown fences, parse JSON, and validate ExtractedLabel plus conflict notes."""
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

    raw_conflicts = payload.pop("conflicts", [])
    conflicts: list[str] = []
    if raw_conflicts is None:
        conflicts = []
    elif isinstance(raw_conflicts, list):
        for item in raw_conflicts:
            if not isinstance(item, str):
                raise InvalidVisionResponseError(
                    "Gemini JSON field 'conflicts' must contain strings."
                )
            note = item.strip()
            if note:
                conflicts.append(note)
    else:
        raise InvalidVisionResponseError(
            "Gemini JSON field 'conflicts' must be a list of strings."
        )

    if payload.get("bsti_mark_seen") is None and "bsti_mark_seen" in payload:
        payload["bsti_mark_seen"] = False

    if isinstance(payload.get("category"), str):
        payload["category"] = payload["category"].strip().lower()

    try:
        extracted = ExtractedLabel.model_validate(payload)
    except ValidationError as exc:
        raise InvalidVisionResponseError(
            f"Gemini JSON failed schema validation: {exc.errors()[0]['msg']}."
        ) from exc

    return VisionExtractionResult(extracted=extracted, conflicts=conflicts)


def parse_extracted_label(raw_text: str) -> ExtractedLabel:
    """Strip markdown fences, parse JSON, and validate against ExtractedLabel."""
    return parse_vision_response(raw_text).extracted


def get_gemini_config() -> tuple[str, str]:
    """Read GEMINI_API_KEY and GEMINI_MODEL from environment variables."""
    _load_env()
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise MissingApiKeyError("GEMINI_API_KEY is missing or not configured.")

    model = (os.getenv("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL
    return api_key, model


def _build_request(
    images: Sequence[tuple[bytes, str]],
) -> tuple[list[types.Part | str], types.GenerateContentConfig]:
    """Construct multimodal prompt contents and generation config for 1-5 images."""
    contents: list[types.Part | str] = [
        *(types.Part.from_bytes(data=data, mime_type=mime_type) for data, mime_type in images),
        EXTRACTION_PROMPT,
    ]
    config = types.GenerateContentConfig(
        temperature=0.1,
        response_mime_type="application/json",
    )
    return contents, config


async def _generate_content(
    api_key: str,
    model: str,
    contents: list[types.Part | str],
    config: types.GenerateContentConfig,
) -> types.GenerateContentResponse:
    """Execute a single async Gemini generate_content request."""
    async with genai.Client(api_key=api_key).aio as aclient:
        return await aclient.models.generate_content(
            model=model,
            contents=contents,
            config=config,
        )


def _normalize_image_inputs(
    images: Sequence[ImageInput | tuple[bytes, str | None]],
) -> list[ImageInput]:
    """Normalize ImageInput objects and (bytes, content_type) tuples."""
    normalized: list[ImageInput] = []
    for item in images:
        if isinstance(item, ImageInput):
            normalized.append(item)
        else:
            data, content_type = item
            normalized.append(ImageInput(data=data, content_type=content_type))
    return normalized


async def extract_label_from_images(
    images: Sequence[ImageInput | tuple[bytes, str | None]],
    *,
    timeout_seconds: float = GEMINI_TIMEOUT_SECONDS,
) -> VisionExtractionResult:
    """Validate 1-5 images, call Gemini once with timeout, and return merged extraction."""
    validated = validate_images(_normalize_image_inputs(images))
    api_key, model = get_gemini_config()
    contents, config = _build_request(validated)

    try:
        response = await asyncio.wait_for(
            _generate_content(api_key, model, contents, config),
            timeout=timeout_seconds,
        )
    except TimeoutError as exc:
        raise VisionTimeoutError(
            f"Gemini vision request timed out after {int(timeout_seconds)} seconds."
        ) from exc
    except genai_errors.APIError as exc:
        safe_msg = _redact_secret(str(exc), api_key)
        raise VisionModelError(f"Gemini vision API error: {safe_msg}") from exc
    except Exception as exc:
        safe_msg = _redact_secret(str(exc), api_key)
        raise VisionModelError(f"Failed to call Gemini vision API: {safe_msg}") from exc

    return parse_vision_response(response.text or "")


async def extract_label_from_image_bytes(
    image_bytes: bytes,
    declared_content_type: str | None = None,
) -> ExtractedLabel:
    """Validate single image bytes, call Gemini vision asynchronously, and return ExtractedLabel."""
    result = await extract_label_from_images(
        [ImageInput(data=image_bytes, content_type=declared_content_type)]
    )
    return result.extracted


def extract_label_from_image_files(
    image_paths: Sequence[str | Path],
) -> VisionExtractionResult:
    """Synchronous helper to extract merged label fields from 1-5 local image files."""
    if not image_paths:
        raise InvalidImageError("At least 1 image file is required.")
    if len(image_paths) > MAX_IMAGES:
        raise InvalidImageError(
            f"At most {MAX_IMAGES} image files are allowed (received {len(image_paths)})."
        )

    inputs: list[ImageInput] = []
    for raw_path in image_paths:
        path = Path(raw_path)
        if not path.is_file():
            raise FileNotFoundError(f"Image file not found: {path}")
        inputs.append(ImageInput(data=path.read_bytes(), filename=path.name))

    return asyncio.run(extract_label_from_images(inputs))


def extract_label_from_image_file(image_path: str | Path) -> ExtractedLabel:
    """Synchronous helper to extract label fields from a single local image file."""
    return extract_label_from_image_files([image_path]).extracted
