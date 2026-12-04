"""Rule engine for evaluating extracted product label fields."""

import calendar
import re
from datetime import date

from app.schemas import CategoryType, ExtractedLabel, VerdictType

MIN_CONFIDENCE = 0.4

VERDICT_PRIORITY: dict[VerdictType, int] = {
    "EXPIRED": 4,
    "SUSPICIOUS": 3,
    "UNREADABLE": 2,
    "LOOKS_OK": 1,
}

# Plausible (min_months, max_months) shelf-life bounds by product category.
SHELF_LIFE_RANGES: dict[str, tuple[int, int]] = {
    "oil": (6, 36),
    "baby_food": (6, 30),
    "spice": (6, 36),
    "cosmetic": (6, 60),
}
DEFAULT_SHELF_LIFE_RANGE: tuple[int, int] = (1, 60)

MONTH_MAP: dict[str, int] = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_RE_YYYY_MM_DD = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$")
_RE_YYYY_MM = re.compile(r"^(\d{4})[-/.](\d{1,2})$")
_RE_MM_YYYY = re.compile(r"^(\d{1,2})[-/.](\d{4})$")
_RE_DD_MM_YYYY = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$")
_RE_DD_MM_YY = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2})$")
_RE_MON_YYYY = re.compile(r"^([A-Za-z]+)[,\s\-/.]+(\d{4})$")
_RE_DD_MON_YYYY = re.compile(r"^(\d{1,2})[\s\-/.]+([A-Za-z]+)[,\s\-/.]+(\d{2,4})$")


def _safe_date(year: int, month: int, day: int | None, *, is_expiry: bool) -> date | None:
    """Construct a date safely, resolving month-only dates and returning None if invalid."""
    if not (1900 <= year <= 2100 and 1 <= month <= 12):
        return None
    resolved_day = day
    if resolved_day is None:
        resolved_day = calendar.monthrange(year, month)[1] if is_expiry else 1
    try:
        return date(year, month, resolved_day)
    except ValueError:
        return None


def _expand_two_digit_year(two_digit_year: int) -> int:
    """Expand a 2-digit year using Python's standard 1969-2068 pivot."""
    return 2000 + two_digit_year if two_digit_year <= 68 else 1900 + two_digit_year


def parse_date(value: str | None, *, is_expiry: bool = False) -> date | None:
    """Parse common label date formats into a date object, or return None if unparseable.

    Supported formats include YYYY-MM-DD, YYYY-MM, MM/YYYY (e.g. 12/2026),
    MON YYYY (e.g. DEC 2026), DD-MM-YY (e.g. 12-12-26), and DD.MM.YYYY (e.g. 12.12.2026).
    Month-only dates resolve to the last day of the month when is_expiry is True,
    or the first day of the month otherwise.
    """
    if not value or not isinstance(value, str):
        return None

    text = " ".join(value.strip().split())
    if not text:
        return None

    if match := _RE_YYYY_MM_DD.match(text):
        year, month, day = map(int, match.groups())
        return _safe_date(year, month, day, is_expiry=is_expiry)

    if match := _RE_YYYY_MM.match(text):
        year, month = map(int, match.groups())
        return _safe_date(year, month, None, is_expiry=is_expiry)

    if match := _RE_MM_YYYY.match(text):
        month, year = map(int, match.groups())
        return _safe_date(year, month, None, is_expiry=is_expiry)

    if match := _RE_DD_MM_YYYY.match(text):
        day, month, year = map(int, match.groups())
        return _safe_date(year, month, day, is_expiry=is_expiry)

    if match := _RE_DD_MM_YY.match(text):
        day, month, yy = map(int, match.groups())
        year = _expand_two_digit_year(yy)
        return _safe_date(year, month, day, is_expiry=is_expiry)

    if match := _RE_MON_YYYY.match(text):
        mon_str, year_str = match.groups()
        month = MONTH_MAP.get(mon_str.lower())
        if month is None:
            return None
        return _safe_date(int(year_str), month, None, is_expiry=is_expiry)

    if match := _RE_DD_MON_YYYY.match(text):
        day_str, mon_str, year_str = match.groups()
        month = MONTH_MAP.get(mon_str.lower())
        if month is None:
            return None
        year = int(year_str)
        if len(year_str) == 2:
            year = _expand_two_digit_year(year)
        return _safe_date(year, month, int(day_str), is_expiry=is_expiry)

    return None


def calculate_shelf_life_months(mfg: date, exp: date) -> int:
    """Return approximate shelf life in calendar months between mfg and exp."""
    months = (exp.year - mfg.year) * 12 + (exp.month - mfg.month)
    # Guard against end-of-month to next-month-start spans (e.g. Jan 31 -> Feb 1) counting as 1 month.
    if months == 1 and (exp - mfg).days < 25:
        return 0
    return months


def check_shelf_life(category: CategoryType | None, mfg: date, exp: date) -> str | None:
    """Return a reason string if shelf life is outside the plausible range for category."""
    min_months, max_months = SHELF_LIFE_RANGES.get(
        category or "",
        DEFAULT_SHELF_LIFE_RANGE,
    )
    months = calculate_shelf_life_months(mfg, exp)
    if months < min_months or months > max_months:
        label = category or "other"
        return (
            f"Implausible shelf life ({months} months) for category '{label}' "
            f"(expected {min_months}-{max_months} months)."
        )
    return None


def evaluate_label(
    extracted: ExtractedLabel,
    today: date | None = None,
) -> tuple[VerdictType, list[str]]:
    """Evaluate extracted label fields against validation rules and return (verdict, reasons)."""
    ref_today = today or date.today()
    mfg = parse_date(extracted.mfg_date, is_expiry=False)
    exp = parse_date(extracted.exp_date, is_expiry=True)

    reasons: list[str] = []
    verdicts: list[VerdictType] = ["LOOKS_OK"]

    low_confidence = extracted.confidence < MIN_CONFIDENCE
    both_dates_missing = mfg is None and exp is None
    is_unreadable = low_confidence or both_dates_missing

    # Rule 1: low confidence or both dates null/unparseable -> UNREADABLE.
    if low_confidence:
        reasons.append(f"Low extraction confidence ({extracted.confidence:.2f}).")
        verdicts.append("UNREADABLE")
    if both_dates_missing:
        reasons.append("Both manufacture and expiry dates are missing or unreadable.")
        verdicts.append("UNREADABLE")

    # Rule 2: exp_date < today -> EXPIRED.
    if exp is not None and exp < ref_today:
        reasons.append(f"Product expired on {exp.isoformat()}.")
        verdicts.append("EXPIRED")

    # Rules 3 & 4: require both mfg_date and exp_date; skipped silently if either is null.
    if mfg is not None and exp is not None:
        if exp < mfg:
            reasons.append(
                f"Expiry date ({exp.isoformat()}) is before manufacture date ({mfg.isoformat()})."
            )
            verdicts.append("SUSPICIOUS")
        elif shelf_issue := check_shelf_life(extracted.category, mfg, exp):
            reasons.append(shelf_issue)
            verdicts.append("SUSPICIOUS")

    # Rule 5: missing batch_no -> SUSPICIOUS (only when label is otherwise readable).
    batch_missing = not extracted.batch_no or not extracted.batch_no.strip()
    if batch_missing and not is_unreadable:
        reasons.append("No batch number found.")
        verdicts.append("SUSPICIOUS")

    # Rule 6: missing BSTI mark is informational only; never changes verdict.
    if not extracted.bsti_mark_seen:
        reasons.append("No BSTI mark visible; imported products may not carry one.")

    if exp is None and not is_unreadable:
        reasons.append("Expiry date not visible; expiration could not be verified.")

    verdict = max(verdicts, key=lambda v: VERDICT_PRIORITY[v])
    if verdict == "LOOKS_OK" and not reasons:
        reasons.append("All label checks passed.")

    return verdict, reasons
