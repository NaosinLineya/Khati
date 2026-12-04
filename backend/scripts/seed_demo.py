"""Seed 12 realistic demo community reports around Dhaka, Chattogram, and Sylhet."""

import sys
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db import get_database_path, seed_demo_reports  # noqa: E402
from app.schemas import ReportCreate  # noqa: E402

load_dotenv(dotenv_path=BACKEND_DIR / ".env", override=False)

DEMO_REPORTS: list[tuple[ReportCreate, str]] = [
    # --- Dhaka (4 reports) ---
    (
        ReportCreate(
            product_name="Pran Mustard Oil 500ml",
            batch_no="DEMO-B042",
            issue_type="counterfeit_suspected",
            lat=23.7515,
            lng=90.3928,
            note="Karwan Bazar wholesale stall: blurry BSTI seal and loose cap ring.",
        ),
        "2026-12-01T09:15:00.000000Z",
    ),
    (
        ReportCreate(
            product_name="Cerelac Wheat & Milk 400g",
            batch_no="CL-2509",
            issue_type="expired",
            lat=23.8069,
            lng=90.3687,
            note="Mirpur-10 pharmacy shelf had boxes 2 months past expiry.",
        ),
        "2026-12-01T14:30:00.000000Z",
    ),
    (
        ReportCreate(
            product_name="Radhuni Turmeric Powder 200g",
            batch_no="RT-881",
            issue_type="adulterated",
            lat=23.7461,
            lng=90.3742,
            note="Dhanmondi corner grocery: unusual bright dye residue in water test.",
        ),
        "2026-12-02T07:45:00.000000Z",
    ),
    (
        ReportCreate(
            product_name="Fair & Lovely Glow Cream 50g",
            batch_no=None,
            issue_type="no_batch_info",
            lat=23.8693,
            lng=90.3987,
            note="Uttara Sector 7 cosmetics shop: batch and date stamp rubbed off.",
        ),
        "2026-12-02T16:10:00.000000Z",
    ),
    # --- Chattogram (4 reports) ---
    (
        ReportCreate(
            product_name="Pran Mustard Oil 500ml",
            batch_no="DEMO-B042",
            issue_type="counterfeit_suspected",
            lat=22.3257,
            lng=91.8126,
            note="Agrabad retail market: mismatched font on expiry stamp vs genuine bottle.",
        ),
        "2026-12-02T19:20:00.000000Z",
    ),
    (
        ReportCreate(
            product_name="Rupchanda Fortified Soyabean Oil 5L",
            batch_no="RP-410A",
            issue_type="expired",
            lat=22.3591,
            lng=91.8215,
            note="GEC Circle superstore clearance bin contained expired 5L jars.",
        ),
        "2026-12-03T06:05:00.000000Z",
    ),
    (
        ReportCreate(
            product_name="ACI Pure Chili Powder 200g",
            batch_no="ACI-119",
            issue_type="adulterated",
            lat=22.3575,
            lng=91.8397,
            note="Chawkbazar bazar packet tasted gritty with unsealed inner pouch.",
        ),
        "2026-12-03T11:40:00.000000Z",
    ),
    (
        ReportCreate(
            product_name="Lactogen 1 Infant Formula 400g",
            batch_no="LG-902",
            issue_type="other",
            lat=22.3372,
            lng=91.7851,
            note="Halishahar store: sticker placed over original printed expiry date.",
        ),
        "2026-12-03T15:55:00.000000Z",
    ),
    # --- Sylhet (4 reports) ---
    (
        ReportCreate(
            product_name="Pran Mustard Oil 500ml",
            batch_no="DEMO-B042",
            issue_type="adulterated",
            lat=24.8949,
            lng=91.8687,
            note="Zindabazar grocery: rancid smell and cloudy sediment at bottom.",
        ),
        "2026-12-03T20:10:00.000000Z",
    ),
    (
        ReportCreate(
            product_name="Parachute Coconut Oil 200ml",
            batch_no="PC-774",
            issue_type="counterfeit_suspected",
            lat=24.9046,
            lng=91.8673,
            note="Amberkhana market: off-color bottle plastic and crooked label.",
        ),
        "2026-12-04T05:30:00.000000Z",
    ),
    (
        ReportCreate(
            product_name="Teer Soyabean Oil 2L",
            batch_no="TR-308",
            issue_type="expired",
            lat=24.8965,
            lng=91.8842,
            note="Shibganj shop selling stock past November 2026 expiry.",
        ),
        "2026-12-04T08:45:00.000000Z",
    ),
    (
        ReportCreate(
            product_name="Meril Baby Lotion 200ml",
            batch_no=None,
            issue_type="no_batch_info",
            lat=24.9012,
            lng=91.8548,
            note="Subidbazar store: missing manufacturing and batch print on back.",
        ),
        "2026-12-04T11:15:00.000000Z",
    ),
]


def seed(db_path: Path | None = None) -> tuple[int, int]:
    """Insert demo reports into SQLite without duplicating existing demo records."""
    target = db_path or get_database_path()
    return seed_demo_reports(DEMO_REPORTS, db_path=target)


def main() -> int:
    """Run the demo seed script and print a short status summary."""
    target = get_database_path()
    inserted, total_demo = seed(target)
    print(
        f"Seeded {inserted} new demo report(s) into {target} "
        f"(total demo reports: {total_demo})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
