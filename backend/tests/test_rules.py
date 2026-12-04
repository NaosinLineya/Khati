"""Unit and integration tests for the Khati rule engine and /analyze wiring."""

import asyncio
import io
from datetime import date

import pytest
from starlette.datastructures import Headers, UploadFile

from app import main as app_main
from app.rules import (
    _expand_two_digit_year,
    _safe_date,
    calculate_shelf_life_months,
    check_shelf_life,
    evaluate_label,
    parse_date,
)
from app.schemas import ExtractedLabel
from app.vision import ImageInput, VisionExtractionResult

TODAY = date(2026, 12, 4)


def make_label(**overrides: object) -> ExtractedLabel:
    """Build a valid default ExtractedLabel with optional field overrides."""
    defaults: dict[str, object] = {
        "product_name": "Rupchanda Soybean Oil",
        "category": "oil",
        "batch_no": "B-2026-01",
        "mfg_date": "2026-01-01",
        "exp_date": "2027-06-01",
        "bsti_mark_seen": True,
        "confidence": 0.95,
    }
    defaults.update(overrides)
    return ExtractedLabel(**defaults)


# ---------------------------------------------------------------------------
# Date parsing and helper tests
# ---------------------------------------------------------------------------


def test_safe_date_valid_and_invalid() -> None:
    assert _safe_date(2026, 12, 4, is_expiry=False) == date(2026, 12, 4)
    assert _safe_date(2024, 2, None, is_expiry=True) == date(2024, 2, 29)
    assert _safe_date(2024, 2, None, is_expiry=False) == date(2024, 2, 1)
    assert _safe_date(2026, 2, 30, is_expiry=True) is None
    assert _safe_date(2026, 13, 1, is_expiry=False) is None
    assert _safe_date(1800, 1, 1, is_expiry=False) is None


def test_expand_two_digit_year() -> None:
    assert _expand_two_digit_year(26) == 2026
    assert _expand_two_digit_year(0) == 2000
    assert _expand_two_digit_year(68) == 2068
    assert _expand_two_digit_year(69) == 1969
    assert _expand_two_digit_year(99) == 1999


@pytest.mark.parametrize(
    ("raw", "is_expiry", "expected"),
    [
        ("2026-12-04", False, date(2026, 12, 4)),
        ("2026-12-04", True, date(2026, 12, 4)),
        ("2026-02", False, date(2026, 2, 1)),
        ("2026-02", True, date(2026, 2, 28)),
        ("2024-02", True, date(2024, 2, 29)),
        ("12/2026", False, date(2026, 12, 1)),
        ("12/2026", True, date(2026, 12, 31)),
        ("DEC 2026", False, date(2026, 12, 1)),
        ("DEC 2026", True, date(2026, 12, 31)),
        ("dec 2026", True, date(2026, 12, 31)),
        ("December 2026", True, date(2026, 12, 31)),
        ("12-12-26", False, date(2026, 12, 12)),
        ("25-12-26", True, date(2026, 12, 25)),
        ("12.12.2026", False, date(2026, 12, 12)),
        ("25.12.2026", True, date(2026, 12, 25)),
        ("15 DEC 2026", True, date(2026, 12, 15)),
    ],
)
def test_parse_date_supported_formats(
    raw: str, is_expiry: bool, expected: date
) -> None:
    assert parse_date(raw, is_expiry=is_expiry) == expected


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "   ",
        "not-a-date",
        "2026-13-01",
        "2026-02-30",
        "13/2026",
        "FOO 2026",
        "32.12.2026",
        "31-04-26",
    ],
)
def test_parse_date_unparseable_returns_none(raw: str | None) -> None:
    assert parse_date(raw, is_expiry=False) is None
    assert parse_date(raw, is_expiry=True) is None


# ---------------------------------------------------------------------------
# Shelf-life helper tests
# ---------------------------------------------------------------------------


def test_calculate_shelf_life_months() -> None:
    assert calculate_shelf_life_months(date(2026, 1, 1), date(2026, 7, 1)) == 6
    assert calculate_shelf_life_months(date(2026, 1, 1), date(2029, 1, 31)) == 36
    assert calculate_shelf_life_months(date(2026, 1, 31), date(2026, 2, 1)) == 0
    assert calculate_shelf_life_months(date(2026, 6, 1), date(2026, 1, 1)) == -5


def test_check_shelf_life_ranges() -> None:
    # Oil: 6-36 months
    assert check_shelf_life("oil", date(2026, 1, 1), date(2026, 7, 1)) is None
    assert check_shelf_life("oil", date(2026, 1, 1), date(2029, 1, 31)) is None
    assert check_shelf_life("oil", date(2026, 1, 1), date(2026, 3, 1)) is not None
    assert check_shelf_life("oil", date(2026, 1, 1), date(2030, 6, 1)) is not None

    # Baby food: 6-30 months
    assert check_shelf_life("baby_food", date(2026, 1, 1), date(2028, 7, 1)) is None
    assert check_shelf_life("baby_food", date(2026, 1, 1), date(2029, 1, 1)) is not None


# ---------------------------------------------------------------------------
# Rule engine evaluation tests
# ---------------------------------------------------------------------------


def test_looks_ok_valid_product() -> None:
    label = make_label()
    verdict, reasons = evaluate_label(label, today=TODAY)
    assert verdict == "LOOKS_OK"
    assert reasons


def test_expired_product() -> None:
    label = make_label(mfg_date="2024-01-01", exp_date="2026-12-03")
    verdict, reasons = evaluate_label(label, today=TODAY)
    assert verdict == "EXPIRED"
    assert any("expired" in reason.lower() for reason in reasons)


def test_expiring_today_is_not_expired() -> None:
    label = make_label(mfg_date="2025-12-04", exp_date="2026-12-04")
    verdict, _ = evaluate_label(label, today=TODAY)
    assert verdict == "LOOKS_OK"


def test_month_only_expiry_uses_last_day_of_month() -> None:
    # Today is 2026-12-04; "12/2026" and "DEC 2026" resolve to 2026-12-31 (not expired).
    for fmt in ("2026-12", "12/2026", "DEC 2026"):
        label = make_label(mfg_date="2025-12-01", exp_date=fmt)
        verdict, _ = evaluate_label(label, today=TODAY)
        assert verdict == "LOOKS_OK"

    # When today is 2027-01-01, "DEC 2026" (2026-12-31) is expired.
    label_dec = make_label(mfg_date="2025-12-01", exp_date="DEC 2026")
    verdict_after, _ = evaluate_label(label_dec, today=date(2027, 1, 1))
    assert verdict_after == "EXPIRED"


def test_expiry_before_manufacture() -> None:
    label = make_label(mfg_date="2027-06-01", exp_date="2027-03-01")
    verdict, reasons = evaluate_label(label, today=TODAY)
    assert verdict == "SUSPICIOUS"
    assert any("before manufacture" in reason.lower() for reason in reasons)


def test_implausible_shelf_life_too_short_and_too_long() -> None:
    short_oil = make_label(category="oil", mfg_date="2026-11-01", exp_date="2027-01-01")
    verdict_short, reasons_short = evaluate_label(short_oil, today=TODAY)
    assert verdict_short == "SUSPICIOUS"
    assert any("shelf life" in reason.lower() for reason in reasons_short)

    long_baby_food = make_label(
        category="baby_food", mfg_date="2026-01-01", exp_date="2029-06-01"
    )
    verdict_long, reasons_long = evaluate_label(long_baby_food, today=TODAY)
    assert verdict_long == "SUSPICIOUS"
    assert any("shelf life" in reason.lower() for reason in reasons_long)


def test_missing_batch_number() -> None:
    for batch_value in (None, "", "   "):
        label = make_label(batch_no=batch_value)
        verdict, reasons = evaluate_label(label, today=TODAY)
        assert verdict == "SUSPICIOUS"
        assert any("batch" in reason.lower() for reason in reasons)


def test_missing_bsti_stays_looks_ok_with_informational_note() -> None:
    label = make_label(category="oil", bsti_mark_seen=False)
    verdict, reasons = evaluate_label(label, today=TODAY)
    assert verdict == "LOOKS_OK"
    assert any("bsti" in reason.lower() for reason in reasons)


def test_low_confidence_returns_unreadable() -> None:
    label = make_label(confidence=0.39)
    verdict, reasons = evaluate_label(label, today=TODAY)
    assert verdict == "UNREADABLE"
    assert any("confidence" in reason.lower() for reason in reasons)

    blank_label = ExtractedLabel(bsti_mark_seen=False, confidence=0.2)
    verdict_blank, _ = evaluate_label(blank_label, today=TODAY)
    assert verdict_blank == "UNREADABLE"


def test_null_mfg_date_skips_mfg_rules_silently() -> None:
    label_ok = make_label(mfg_date=None, exp_date="2027-06-01")
    verdict_ok, reasons_ok = evaluate_label(label_ok, today=TODAY)
    assert verdict_ok == "LOOKS_OK"
    assert not any("manufacture" in r.lower() or "shelf life" in r.lower() for r in reasons_ok)

    label_expired = make_label(mfg_date=None, exp_date="2025-01-01")
    verdict_exp, _ = evaluate_label(label_expired, today=TODAY)
    assert verdict_exp == "EXPIRED"


def test_null_exp_date_without_low_confidence() -> None:
    label = make_label(mfg_date="2026-01-01", exp_date=None)
    verdict, reasons = evaluate_label(label, today=TODAY)
    assert verdict == "LOOKS_OK"
    assert any("expiry" in reason.lower() for reason in reasons)


def test_both_dates_null_or_unparseable_returns_unreadable() -> None:
    label_null = make_label(mfg_date=None, exp_date=None)
    verdict_null, _ = evaluate_label(label_null, today=TODAY)
    assert verdict_null == "UNREADABLE"

    label_bad = make_label(mfg_date="bad-date", exp_date="99/9999")
    verdict_bad, _ = evaluate_label(label_bad, today=TODAY)
    assert verdict_bad == "UNREADABLE"


def test_verdict_priority_expired_gt_suspicious_gt_unreadable_gt_looks_ok() -> None:
    # EXPIRED beats SUSPICIOUS and UNREADABLE
    expired_suspicious_unreadable = make_label(
        mfg_date="2026-06-01",
        exp_date="2025-01-01",
        batch_no=None,
        confidence=0.2,
    )
    verdict1, reasons1 = evaluate_label(expired_suspicious_unreadable, today=TODAY)
    assert verdict1 == "EXPIRED"
    assert any("expired" in r.lower() for r in reasons1)
    assert any("before manufacture" in r.lower() for r in reasons1)
    assert any("confidence" in r.lower() for r in reasons1)

    # SUSPICIOUS beats UNREADABLE
    suspicious_unreadable = make_label(
        mfg_date="2027-06-01",
        exp_date="2027-01-01",
        confidence=0.2,
    )
    verdict2, reasons2 = evaluate_label(suspicious_unreadable, today=TODAY)
    assert verdict2 == "SUSPICIOUS"
    assert any("before manufacture" in r.lower() for r in reasons2)
    assert any("confidence" in r.lower() for r in reasons2)


@pytest.mark.parametrize(
    ("mfg_str", "exp_str"),
    [
        ("2026-01-15", "2027-07-15"),
        ("2026-01", "2027-07"),
        ("01/2026", "12/2026"),
        ("JAN 2026", "DEC 2026"),
        ("15-01-26", "12-12-26"),
        ("15.01.2026", "12.12.2026"),
    ],
)
def test_evaluate_label_with_all_date_formats(mfg_str: str, exp_str: str) -> None:
    label = make_label(mfg_date=mfg_str, exp_date=exp_str)
    verdict, _ = evaluate_label(label, today=TODAY)
    assert verdict == "LOOKS_OK"


# ---------------------------------------------------------------------------
# POST /analyze endpoint wiring test
# ---------------------------------------------------------------------------


def test_analyze_endpoint_uses_rule_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_extract(
        images: list[ImageInput],
        *,
        timeout_seconds: float = 35.0,
    ) -> VisionExtractionResult:
        return VisionExtractionResult(
            extracted=make_label(
                mfg_date="2024-01-01",
                exp_date="2025-01-01",
                bsti_mark_seen=False,
            ),
            conflicts=[],
        )

    monkeypatch.setattr(app_main, "extract_label_from_images", fake_extract)

    upload = UploadFile(
        file=io.BytesIO(b"\xff\xd8\xff\xe0fake-jpeg"),
        filename="label.jpg",
        headers=Headers({"content-type": "image/jpeg"}),
    )
    response = asyncio.run(app_main.analyze(images=[upload]))
    assert response.verdict == "EXPIRED"
    assert any("expired" in r.lower() for r in response.reasons)
    assert any("bsti" in r.lower() for r in response.reasons)
