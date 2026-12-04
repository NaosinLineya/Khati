"""Tests for SQLite-backed /reports API endpoints and demo seeding script."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import insert_report
from app.main import app
from app.schemas import ReportCreate
from scripts import seed_demo

REPORT_KEYS = {
    "id",
    "product_name",
    "batch_no",
    "issue_type",
    "lat",
    "lng",
    "note",
    "created_at",
    "is_demo",
}


@pytest.fixture
def temp_db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point DATABASE_PATH to a fresh nested SQLite path inside pytest tmp_path."""
    db_file = tmp_path / "nested_data" / "khati_test.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    return db_file


@pytest.fixture
def client(temp_db_path: Path) -> TestClient:
    """Provide a FastAPI TestClient configured with an isolated temporary database."""
    with TestClient(app) as test_client:
        yield test_client


def _valid_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "product_name": "Sunrise Mustard Oil 500ml",
        "batch_no": "B-101",
        "issue_type": "counterfeit_suspected",
        "lat": 23.7515,
        "lng": 90.3928,
        "note": "Seal looks tampered with.",
    }
    payload.update(overrides)
    return payload


def test_create_and_list_valid_report_creates_missing_folder(
    client: TestClient,
    temp_db_path: Path,
) -> None:
    assert temp_db_path.exists()
    assert client.get("/reports").json() == []

    res = client.post("/reports", json=_valid_payload())
    assert res.status_code == 201
    created = res.json()
    assert set(created.keys()) == REPORT_KEYS
    assert isinstance(created["id"], int)
    assert created["product_name"] == "Sunrise Mustard Oil 500ml"
    assert created["batch_no"] == "B-101"
    assert created["issue_type"] == "counterfeit_suspected"
    assert created["lat"] == pytest.approx(23.7515)
    assert created["lng"] == pytest.approx(90.3928)
    assert created["note"] == "Seal looks tampered with."
    assert isinstance(created["created_at"], str) and created["created_at"]
    assert created["is_demo"] is False

    # Optional fields omitted
    res_minimal = client.post(
        "/reports",
        json={
            "product_name": "Soft Cloud Baby Lotion",
            "issue_type": "no_batch_info",
            "lat": 24.9012,
            "lng": 91.8548,
        },
    )
    assert res_minimal.status_code == 201
    minimal = res_minimal.json()
    assert minimal["batch_no"] is None
    assert minimal["note"] is None
    assert minimal["is_demo"] is False

    listed = client.get("/reports")
    assert listed.status_code == 200
    assert len(listed.json()) == 2


@pytest.mark.parametrize("missing_field", ["product_name", "issue_type", "lat", "lng"])
def test_create_report_rejects_missing_required_field_with_422(
    client: TestClient,
    missing_field: str,
) -> None:
    payload = _valid_payload()
    payload.pop(missing_field)
    res = client.post("/reports", json=payload)
    assert res.status_code == 422


def test_create_report_validates_product_name_and_batch_no_lengths(
    client: TestClient,
) -> None:
    assert client.post("/reports", json=_valid_payload(product_name="")).status_code == 422
    assert client.post("/reports", json=_valid_payload(product_name="   ")).status_code == 422
    assert (
        client.post("/reports", json=_valid_payload(product_name="x" * 121)).status_code == 422
    )
    assert client.post("/reports", json=_valid_payload(batch_no="B" * 51)).status_code == 422

    ok_max = client.post(
        "/reports",
        json=_valid_payload(product_name="p" * 120, batch_no="b" * 50),
    )
    assert ok_max.status_code == 201


def test_create_report_rejects_bad_issue_type_with_422(client: TestClient) -> None:
    res = client.post("/reports", json=_valid_payload(issue_type="fake_type"))
    assert res.status_code == 422

    for issue_type in (
        "expired",
        "counterfeit_suspected",
        "adulterated",
        "no_batch_info",
        "other",
    ):
        ok = client.post("/reports", json=_valid_payload(issue_type=issue_type))
        assert ok.status_code == 201
        assert ok.json()["issue_type"] == issue_type


@pytest.mark.parametrize(
    ("lat", "lng"),
    [
        (-90.01, 90.0),
        (90.01, 90.0),
        (23.7, -180.01),
        (23.7, 180.01),
        (True, 90.0),
        (23.7, False),
    ],
)
def test_create_report_rejects_bad_lat_lng_with_422(
    client: TestClient,
    lat: object,
    lng: object,
) -> None:
    res = client.post("/reports", json=_valid_payload(lat=lat, lng=lng))
    assert res.status_code == 422


def test_create_report_accepts_boundary_lat_lng(client: TestClient) -> None:
    res_min = client.post("/reports", json=_valid_payload(lat=-90.0, lng=-180.0))
    res_max = client.post("/reports", json=_valid_payload(lat=90.0, lng=180.0))
    assert res_min.status_code == 201
    assert res_max.status_code == 201


def test_create_report_rejects_too_long_note_with_422(client: TestClient) -> None:
    res_too_long = client.post("/reports", json=_valid_payload(note="n" * 501))
    assert res_too_long.status_code == 422

    res_exact = client.post("/reports", json=_valid_payload(note="n" * 500))
    assert res_exact.status_code == 201
    assert len(res_exact.json()["note"]) == 500


def test_get_reports_returns_newest_first_order(client: TestClient) -> None:
    first = client.post("/reports", json=_valid_payload(product_name="First Item")).json()
    second = client.post("/reports", json=_valid_payload(product_name="Second Item")).json()
    third = client.post("/reports", json=_valid_payload(product_name="Third Item")).json()

    res = client.get("/reports")
    assert res.status_code == 200
    items = res.json()
    assert [item["id"] for item in items] == [third["id"], second["id"], first["id"]]
    assert [item["product_name"] for item in items] == [
        "Third Item",
        "Second Item",
        "First Item",
    ]


def test_get_reports_filters_by_exact_case_insensitive_batch_no(
    client: TestClient,
) -> None:
    r1 = client.post(
        "/reports",
        json=_valid_payload(product_name="Product A", batch_no="ABC123"),
    ).json()
    r2 = client.post(
        "/reports",
        json=_valid_payload(product_name="Product B", batch_no="abc123"),
    ).json()
    client.post(
        "/reports",
        json=_valid_payload(product_name="Product C", batch_no="ABC1234"),
    )
    client.post(
        "/reports",
        json=_valid_payload(product_name="Product D", batch_no=None),
    )

    res = client.get("/reports", params={"batch_no": "AbC123"})
    assert res.status_code == 200
    filtered = res.json()
    assert [item["id"] for item in filtered] == [r2["id"], r1["id"]]


def test_reports_preserve_cors_headers_for_frontend_origin(client: TestClient) -> None:
    res = client.get("/reports", headers={"Origin": "http://localhost:5173"})
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_seed_demo_replaces_demo_rows_idempotently_with_shared_batch(
    client: TestClient,
    temp_db_path: Path,
) -> None:
    # Existing user report must remain untouched by demo seeding
    user_report = client.post(
        "/reports",
        json=_valid_payload(product_name="User Report Item", batch_no="USR-1"),
    ).json()

    # Simulate an older demo row that should be replaced on re-seed
    insert_report(
        ReportCreate(
            product_name="Legacy Demo Oil",
            batch_no="OLD-1",
            issue_type="other",
            lat=23.75,
            lng=90.39,
        ),
        is_demo=True,
        db_path=temp_db_path,
    )

    replaced_first, total_first = seed_demo.seed(temp_db_path)
    assert replaced_first == 1
    assert total_first == 12

    # Second run replaces the 12 demo rows instead of duplicating them
    replaced_second, total_second = seed_demo.seed(temp_db_path)
    assert replaced_second == 12
    assert total_second == 12

    all_reports = client.get("/reports").json()
    assert len(all_reports) == 13
    demo_reports = [item for item in all_reports if item["is_demo"] is True]
    assert len(demo_reports) == 12
    assert all(item["product_name"] != "Legacy Demo Oil" for item in demo_reports)
    assert any(item["id"] == user_report["id"] and item["is_demo"] is False for item in all_reports)

    shared_batch = client.get("/reports", params={"batch_no": "demo-b042"}).json()
    assert len(shared_batch) == 3
    assert {item["product_name"] for item in shared_batch} == {"Sunrise Mustard Oil 500ml"}
