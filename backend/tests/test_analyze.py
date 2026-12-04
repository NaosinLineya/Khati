"""Tests for multi-image /analyze endpoint, Gemini vision integration, and try_image CLI."""

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas import ExtractedLabel
from app.vision import (
    EXTRACTION_PROMPT,
    GEMINI_TIMEOUT_SECONDS,
    MAX_FILE_BYTES,
    MAX_IMAGES,
    MAX_TOTAL_BYTES,
    ImageInput,
    InvalidImageError,
    InvalidVisionResponseError,
    VisionExtractionResult,
    VisionModelError,
    VisionTimeoutError,
    extract_label_from_images,
    parse_vision_response,
    validate_images,
)
from scripts import try_image

JPEG_HEADER = b"\xff\xd8\xff\xe0fake-jpeg"
PNG_HEADER = b"\x89PNG\r\n\x1a\nfake-png"
WEBP_HEADER = b"RIFF\x00\x00\x00\x00WEBPfake"


@pytest.fixture
def client() -> TestClient:
    """Provide a FastAPI TestClient for HTTP endpoint tests."""
    return TestClient(app)


# ---------------------------------------------------------------------------
# Vision validation, prompt, parsing, and timeout tests
# ---------------------------------------------------------------------------


def test_limits_and_timeout_constants() -> None:
    assert MAX_IMAGES == 5
    assert MAX_FILE_BYTES == 5 * 1024 * 1024
    assert MAX_TOTAL_BYTES == 15 * 1024 * 1024
    assert GEMINI_TIMEOUT_SECONDS == 35.0


def test_prompt_covers_merging_nulls_and_conflicts() -> None:
    lowered = EXTRACTION_PROMPT.lower()
    assert "1 to 5" in lowered
    assert "combine" in lowered
    assert "null" in lowered
    assert "conflict" in lowered
    assert "most legible" in lowered
    assert "confidence" in lowered


def test_prompt_covers_reading_date_labels_formats_and_uncertainty() -> None:
    lowered = EXTRACTION_PROMPT.lower()

    # READING THE IMAGE
    assert "rotated or sideways" in lowered
    for bn, en in zip("০১২৩৪৫৬৭৮৯", "0123456789", strict=True):
        assert f"{bn}={en}" in EXTRACTION_PROMPT

    # DATE LABELS
    for mfg_label in (
        "উৎপাদন",
        "উৎপাদনের তারিখ",
        "উৎ",
        "উঃ",
        "উৎপা",
        "Mfg",
        "MFG",
        "MFD",
        "Mfd",
        "Prod",
        "Production",
        "Manufactured",
    ):
        assert mfg_label in EXTRACTION_PROMPT
    for exp_label in (
        "মেয়াদ",
        "মেয়াদোত্তীর্ণ",
        "মেয়াদ উত্তীর্ণ",
        "মেঃ",
        "মে",
        "Exp",
        "EXP",
        "Expiry",
        "Best Before",
        "BB",
        "Use By",
    ):
        assert exp_label in EXTRACTION_PROMPT
    assert "not to its position" in lowered
    assert "earlier than the expiry date" in lowered

    # DATE FORMATS
    for fmt in ("dd/mm/yyyy", "dd/mm/yy", "dd-mm-yy", "mm/yyyy", "20yy"):
        assert fmt in lowered
    assert "never read a year as a day" in lowered
    assert "6 to 36 months" in lowered
    assert "re-read the digits" in lowered

    # UNCERTAINTY
    assert "never guess a date" in lowered
    assert "below 0.6" in lowered
    assert "date_text_raw" in EXTRACTION_PROMPT


def test_validate_images_accepts_one_to_five_valid_images() -> None:
    validated = validate_images(
        [
            ImageInput(data=JPEG_HEADER, content_type="image/jpeg", filename="front.jpg"),
            ImageInput(data=PNG_HEADER, content_type="image/png", filename="batch.png"),
            ImageInput(data=WEBP_HEADER, content_type="image/webp", filename="bsti.webp"),
        ]
    )
    assert [mime for _, mime in validated] == ["image/jpeg", "image/png", "image/webp"]


def test_validate_images_rejects_empty_too_many_oversize_and_non_images() -> None:
    with pytest.raises(InvalidImageError, match="At least 1"):
        validate_images([])

    too_many = [ImageInput(data=JPEG_HEADER, filename=f"img{i}.jpg") for i in range(6)]
    with pytest.raises(InvalidImageError, match="At most 5"):
        validate_images(too_many)

    too_big = [ImageInput(data=JPEG_HEADER + b"x" * MAX_FILE_BYTES, filename="huge.jpg")]
    with pytest.raises(InvalidImageError, match="5 MB"):
        validate_images(too_big)

    # 4 files x 4 MB = 16 MB (> 15 MB total), even though each file <= 5 MB
    four_mb = JPEG_HEADER + b"0" * (4 * 1024 * 1024 - len(JPEG_HEADER))
    total_too_big = [
        ImageInput(data=four_mb, content_type="image/jpeg", filename=f"p{i}.jpg")
        for i in range(4)
    ]
    with pytest.raises(InvalidImageError, match="15 MB"):
        validate_images(total_too_big)

    non_image = [
        ImageInput(data=JPEG_HEADER, content_type="image/jpeg", filename="ok.jpg"),
        ImageInput(data=b"hello world", content_type="text/plain", filename="notes.txt"),
    ]
    with pytest.raises(InvalidImageError, match="image"):
        validate_images(non_image)

    spoofed_image = [
        ImageInput(data=b"not actually jpeg bytes", content_type="image/jpeg", filename="bad.jpg"),
    ]
    with pytest.raises(InvalidImageError, match="valid image"):
        validate_images(spoofed_image)


def test_parse_vision_response_supports_merged_fields_and_conflicts() -> None:
    raw = """```json
    {
      "product_name": "Pran Mustard Oil",
      "category": "oil",
      "batch_no": "B-99",
      "mfg_date": "2026-02-01",
      "exp_date": "2027-08-01",
      "date_text_raw": "উৎঃ ০১/০২/২৬ মেঃ ০১/০৮/২৭",
      "bsti_mark_seen": true,
      "confidence": 0.62,
      "conflicts": ["Conflicting exp_date across photos (2027-08 vs 2027-09); used most legible value."]
    }
    ```"""
    result = parse_vision_response(raw)
    assert result.extracted.product_name == "Pran Mustard Oil"
    assert result.extracted.batch_no == "B-99"
    assert result.extracted.date_text_raw == "উৎঃ ০১/০২/২৬ মেঃ ০১/০৮/২৭"
    assert result.extracted.bsti_mark_seen is True
    assert result.extracted.confidence == pytest.approx(0.62)
    assert result.conflicts == [
        "Conflicting exp_date across photos (2027-08 vs 2027-09); used most legible value."
    ]


def test_parse_vision_response_treats_date_text_raw_as_optional() -> None:
    raw = json.dumps(
        {
            "product_name": "Fresh Soyabean Oil",
            "category": "oil",
            "batch_no": "F-10",
            "mfg_date": "2026-03",
            "exp_date": "2027-09",
            "bsti_mark_seen": True,
            "confidence": 0.85,
            "conflicts": [],
        }
    )
    result = parse_vision_response(raw)
    assert result.extracted.date_text_raw is None
    assert result.extracted.mfg_date == "2026-03"
    assert result.extracted.exp_date == "2027-09"


def test_parse_vision_response_rejects_bad_conflicts_or_json() -> None:
    with pytest.raises(InvalidVisionResponseError, match="conflicts"):
        parse_vision_response(
            json.dumps(
                {
                    "product_name": None,
                    "category": None,
                    "batch_no": None,
                    "mfg_date": None,
                    "exp_date": None,
                    "bsti_mark_seen": False,
                    "confidence": 0.5,
                    "conflicts": "not-a-list",
                }
            )
        )


def test_extract_label_from_images_sends_all_images_in_single_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")

    recorded_calls: list[dict[str, object]] = []

    async def fake_generate(
        api_key: str,
        model: str,
        contents: list[object],
        config: object,
    ) -> SimpleNamespace:
        recorded_calls.append(
            {
                "api_key": api_key,
                "model": model,
                "contents": contents,
                "config": config,
            }
        )
        return SimpleNamespace(
            text=json.dumps(
                {
                    "product_name": "Radhuni Turmeric Powder",
                    "category": "spice",
                    "batch_no": "RT-12",
                    "mfg_date": "2026-01-01",
                    "exp_date": "2027-06-01",
                    "bsti_mark_seen": True,
                    "confidence": 0.91,
                    "conflicts": [],
                }
            )
        )

    monkeypatch.setattr("app.vision._generate_content", fake_generate)

    result = asyncio.run(
        extract_label_from_images(
            [
                ImageInput(data=JPEG_HEADER, content_type="image/jpeg", filename="front.jpg"),
                ImageInput(data=PNG_HEADER, content_type="image/png", filename="back.png"),
                ImageInput(data=WEBP_HEADER, content_type="image/webp", filename="bsti.webp"),
            ]
        )
    )

    assert len(recorded_calls) == 1
    contents = recorded_calls[0]["contents"]
    assert isinstance(contents, list)
    # 3 image parts + 1 prompt string in a single Gemini call
    assert len(contents) == 4
    assert contents[-1] == EXTRACTION_PROMPT
    assert result.extracted.product_name == "Radhuni Turmeric Powder"
    assert result.conflicts == []


def test_extract_label_from_images_times_out_and_redacts_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret-key")

    async def slow_generate(*args: object, **kwargs: object) -> SimpleNamespace:
        await asyncio.sleep(0.2)
        return SimpleNamespace(text="{}")

    monkeypatch.setattr("app.vision._generate_content", slow_generate)

    with pytest.raises(VisionTimeoutError, match="timed out"):
        asyncio.run(
            extract_label_from_images(
                [ImageInput(data=JPEG_HEADER, content_type="image/jpeg")],
                timeout_seconds=0.01,
            )
        )

    async def failing_generate(*args: object, **kwargs: object) -> SimpleNamespace:
        raise RuntimeError("Upstream error for key super-secret-key")

    monkeypatch.setattr("app.vision._generate_content", failing_generate)

    with pytest.raises(VisionModelError) as exc_info:
        asyncio.run(
            extract_label_from_images(
                [ImageInput(data=JPEG_HEADER, content_type="image/jpeg")]
            )
        )
    assert "super-secret-key" not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)


# ---------------------------------------------------------------------------
# POST /analyze HTTP endpoint tests
# ---------------------------------------------------------------------------


def test_analyze_accepts_multiple_images_and_appends_conflict_reasons(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_count = 0

    async def fake_extract(images: list[ImageInput]) -> VisionExtractionResult:
        nonlocal captured_count
        captured_count = len(images)
        return VisionExtractionResult(
            extracted=ExtractedLabel(
                product_name="Rupchanda Soybean Oil",
                category="oil",
                batch_no="B-2026-01",
                mfg_date="2026-01-01",
                exp_date="2027-07-01",
                bsti_mark_seen=True,
                confidence=0.65,
            ),
            conflicts=[
                "Conflicting exp_date across photos (2027-07 vs 2027-08); used most legible value."
            ],
        )

    monkeypatch.setattr("app.main.extract_label_from_images", fake_extract)

    res = client.post(
        "/analyze",
        files=[
            ("images", ("front.jpg", JPEG_HEADER, "image/jpeg")),
            ("images", ("dates.png", PNG_HEADER, "image/png")),
            ("images", ("bsti.webp", WEBP_HEADER, "image/webp")),
        ],
    )
    assert res.status_code == 200
    assert captured_count == 3
    body = res.json()
    assert set(body["extracted"].keys()) == {
        "product_name",
        "category",
        "batch_no",
        "mfg_date",
        "exp_date",
        "date_text_raw",
        "bsti_mark_seen",
        "confidence",
    }
    assert body["extracted"]["date_text_raw"] is None
    assert body["extracted"]["confidence"] == pytest.approx(0.65)
    assert body["verdict"] == "LOOKS_OK"
    assert any("conflicting exp_date" in reason.lower() for reason in body["reasons"])


def test_analyze_returns_date_text_raw_from_mocked_gemini(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")

    async def fake_generate(*args: object, **kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(
            text=json.dumps(
                {
                    "product_name": "Radhuni Chili Powder",
                    "category": "spice",
                    "batch_no": "RC-42",
                    "mfg_date": "2026-04-01",
                    "exp_date": "2027-10-01",
                    "date_text_raw": "উৎ: ০১/০৪/২৬ মে: ০১/১০/২৭",
                    "bsti_mark_seen": True,
                    "confidence": 0.88,
                    "conflicts": [],
                }
            )
        )

    monkeypatch.setattr("app.vision._generate_content", fake_generate)

    res = client.post(
        "/analyze",
        files=[("images", ("stamp.jpg", JPEG_HEADER, "image/jpeg"))],
    )
    assert res.status_code == 200
    body = res.json()
    assert body["extracted"]["date_text_raw"] == "উৎ: ০১/০৪/২৬ মে: ০১/১০/২৭"
    assert body["extracted"]["mfg_date"] == "2026-04-01"
    assert body["extracted"]["exp_date"] == "2027-10-01"
    assert body["verdict"] == "LOOKS_OK"


def test_analyze_rejects_no_files_with_400(client: TestClient) -> None:
    res = client.post("/analyze")
    assert res.status_code == 400
    assert "at least 1" in res.json()["detail"].lower()


def test_analyze_rejects_more_than_five_files_with_400(client: TestClient) -> None:
    files = [("images", (f"p{i}.jpg", JPEG_HEADER, "image/jpeg")) for i in range(6)]
    res = client.post("/analyze", files=files)
    assert res.status_code == 400
    assert "at most 5" in res.json()["detail"].lower()


def test_analyze_rejects_file_over_5mb_with_400(client: TestClient) -> None:
    oversized = JPEG_HEADER + b"a" * MAX_FILE_BYTES
    res = client.post(
        "/analyze",
        files=[("images", ("huge.jpg", oversized, "image/jpeg"))],
    )
    assert res.status_code == 400
    assert "5 mb" in res.json()["detail"].lower()


def test_analyze_rejects_total_over_15mb_with_400(client: TestClient) -> None:
    four_mb = JPEG_HEADER + b"b" * (4 * 1024 * 1024 - len(JPEG_HEADER))
    files = [("images", (f"img{i}.jpg", four_mb, "image/jpeg")) for i in range(4)]
    res = client.post("/analyze", files=files)
    assert res.status_code == 400
    assert "15 mb" in res.json()["detail"].lower()


def test_analyze_rejects_empty_file_with_400(client: TestClient) -> None:
    res = client.post(
        "/analyze",
        files=[("images", ("empty.jpg", b"", "image/jpeg"))],
    )
    assert res.status_code == 400
    assert "empty" in res.json()["detail"].lower()


def test_analyze_rejects_non_image_file_with_400(client: TestClient) -> None:
    res = client.post(
        "/analyze",
        files=[
            ("images", ("front.jpg", JPEG_HEADER, "image/jpeg")),
            ("images", ("readme.txt", b"plain text", "text/plain")),
        ],
    )
    assert res.status_code == 400
    assert "image" in res.json()["detail"].lower()


def test_analyze_returns_504_on_timeout_and_502_on_model_error(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def timeout_extract(images: list[ImageInput]) -> VisionExtractionResult:
        raise VisionTimeoutError("Gemini vision request timed out after 35 seconds.")

    monkeypatch.setattr("app.main.extract_label_from_images", timeout_extract)
    res_timeout = client.post(
        "/analyze",
        files=[("images", ("front.jpg", JPEG_HEADER, "image/jpeg"))],
    )
    assert res_timeout.status_code == 504
    assert "timed out" in res_timeout.json()["detail"].lower()

    async def model_error_extract(images: list[ImageInput]) -> VisionExtractionResult:
        raise VisionModelError("Gemini vision API error: upstream failure")

    monkeypatch.setattr("app.main.extract_label_from_images", model_error_extract)
    res_model_err = client.post(
        "/analyze",
        files=[("images", ("front.jpg", JPEG_HEADER, "image/jpeg"))],
    )
    assert res_model_err.status_code == 502
    assert "gemini" in res_model_err.json()["detail"].lower()


# ---------------------------------------------------------------------------
# try_image CLI tests
# ---------------------------------------------------------------------------


def test_try_image_cli_accepts_multiple_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    img1 = tmp_path / "front.jpg"
    img2 = tmp_path / "batch.png"
    img1.write_bytes(JPEG_HEADER)
    img2.write_bytes(PNG_HEADER)

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    async def fake_generate(*args: object, **kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(
            text=json.dumps(
                {
                    "product_name": "Teer Soyabean Oil",
                    "category": "oil",
                    "batch_no": "T-55",
                    "mfg_date": "2026-03-01",
                    "exp_date": "2027-09-01",
                    "bsti_mark_seen": True,
                    "confidence": 0.9,
                    "conflicts": [],
                }
            )
        )

    monkeypatch.setattr("app.vision._generate_content", fake_generate)
    monkeypatch.setattr(sys, "argv", ["try_image.py", str(img1), str(img2)])

    exit_code = try_image.main()
    assert exit_code == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["product_name"] == "Teer Soyabean Oil"
    assert printed["batch_no"] == "T-55"


def test_try_image_cli_handles_missing_file_and_conflicts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    missing = tmp_path / "missing.jpg"
    monkeypatch.setattr(sys, "argv", ["try_image.py", str(missing)])
    assert try_image.main() == 1
    assert "not found" in capsys.readouterr().err.lower()

    img1 = tmp_path / "front.jpg"
    img2 = tmp_path / "back.jpg"
    img1.write_bytes(JPEG_HEADER)
    img2.write_bytes(JPEG_HEADER)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    async def conflict_generate(*args: object, **kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(
            text=json.dumps(
                {
                    "product_name": "Teer Soyabean Oil",
                    "category": "oil",
                    "batch_no": "T-55",
                    "mfg_date": "2026-03-01",
                    "exp_date": "2027-09-01",
                    "bsti_mark_seen": True,
                    "confidence": 0.6,
                    "conflicts": ["Conflicting batch_no across photos (T-55 vs T-56)."],
                }
            )
        )

    monkeypatch.setattr("app.vision._generate_content", conflict_generate)
    monkeypatch.setattr(sys, "argv", ["try_image.py", str(img1), str(img2)])
    assert try_image.main() == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["conflicts"] == ["Conflicting batch_no across photos (T-55 vs T-56)."]
