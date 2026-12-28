import os

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture(autouse=True)
def isolate_database_and_files(tmp_path):
    main.app.dependency_overrides.clear()
    main.database.configure_database("sqlite://")
    main.storage.configure_storage(tmp_path / "data")
    main.DATASETS.clear()
    main.DATASET_INFO.clear()
    main.DOCUMENTS.clear()
    yield
    main.app.dependency_overrides.clear()


def register(client, name, email):
    response = client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": "secure-password-123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_registration_hashes_password_and_requires_valid_bearer_token():
    client = TestClient(main.app)

    assert client.get("/api/datasets").status_code == 401
    headers = register(client, "Alice Example", "Alice@Example.com")
    account = client.get("/api/auth/me", headers=headers)
    assert account.status_code == 200
    assert account.json()["email"] == "alice@example.com"

    with main.database.SessionLocal() as db:
        user = db.query(main.models.User).filter_by(email="alice@example.com").one()
        assert user.password_hash != "secure-password-123"
        assert main.auth.verify_password("secure-password-123", user.password_hash)

    invalid = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "incorrect-password"},
    )
    assert invalid.status_code == 401


def test_dataset_files_survive_cache_clear_and_are_owner_scoped():
    client = TestClient(main.app)
    alice = register(client, "Alice", "alice@example.com")
    bob = register(client, "Bob", "bob@example.com")
    upload = client.post(
        "/api/datasets",
        headers=alice,
        files={"file": ("sales.csv", b"product,units_sold,price\nLaptop,2,500\n", "text/csv")},
    )
    assert upload.status_code == 200
    dataset_id = upload.json()["dataset_id"]
    main.DATASETS.clear()

    restored = client.get(
        f"/api/datasets/{dataset_id}/preview",
        headers=alice,
    )
    assert restored.status_code == 200
    assert restored.json()["preview"][0]["product"] == "Laptop"
    eda = client.post("/api/analysis/eda", headers=alice, json={"dataset_id": dataset_id})
    assert eda.status_code == 200
    assert eda.json()["rows"] == 1
    assert client.get(
        f"/api/datasets/{dataset_id}/preview",
        headers=bob,
    ).status_code == 404
    assert client.get("/api/datasets", headers=alice).json()["datasets"][0]["dataset_id"] == dataset_id


def test_visualization_can_select_fields_and_recommends_a_suitable_chart():
    client = TestClient(main.app)
    alice = register(client, "Alice", "alice@example.com")
    bob = register(client, "Bob", "bob@example.com")
    uploaded = client.post(
        "/api/datasets",
        headers=alice,
        files={
            "file": (
                "sales.csv",
                b"date,region,units_sold,price\n"
                b"2025-02-01,West,2,100\n"
                b"2025-01-01,East,3,200\n"
                b"2025-01-02,West,1,100\n",
                "text/csv",
            )
        },
    )
    dataset_id = uploaded.json()["dataset_id"]

    date_chart = client.post(
        f"/api/datasets/{dataset_id}/visualization",
        headers=alice,
        json={"category_column": "date", "metric": "__revenue__"},
    )
    assert date_chart.status_code == 200
    assert date_chart.json()["recommendation"] == "line"
    assert [row["date"] for row in date_chart.json()["rows"]] == [
        "2025-01-01",
        "2025-01-02",
        "2025-02-01",
    ]

    region_chart = client.post(
        f"/api/datasets/{dataset_id}/visualization",
        headers=alice,
        json={"category_column": "region", "metric": "__revenue__"},
    )
    assert region_chart.status_code == 200
    assert region_chart.json()["recommendation"] == "pie"
    assert {row["region"]: row["value"] for row in region_chart.json()["rows"]} == {
        "West": 300,
        "East": 600,
    }

    assert client.post(
        f"/api/datasets/{dataset_id}/visualization",
        headers=bob,
        json={"category_column": "region", "metric": "__revenue__"},
    ).status_code == 404
    assert client.post(
        f"/api/datasets/{dataset_id}/visualization",
        headers=alice,
        json={"category_column": "region", "metric": "missing"},
    ).status_code == 422


def test_metadata_and_dataset_reload_after_database_engine_restart(tmp_path):
    database_path = (tmp_path / "durable.db").as_posix()
    database_url = f"sqlite:///{database_path}"
    main.database.configure_database(database_url)
    client = TestClient(main.app)
    headers = register(client, "Durable User", "durable@example.com")
    uploaded = client.post(
        "/api/datasets",
        headers=headers,
        files={"file": ("durable.csv", b"category,value\nA,42\n", "text/csv")},
    )
    dataset_id = uploaded.json()["dataset_id"]

    main.DATASETS.clear()
    main.database.configure_database(database_url)
    restored = client.get("/api/datasets/latest", headers=headers)
    preview = client.get(f"/api/datasets/{dataset_id}/preview", headers=headers)

    assert restored.status_code == 200
    assert restored.json()["dataset"]["dataset_id"] == dataset_id
    assert preview.status_code == 200
    assert preview.json()["preview"] == [{"category": "A", "value": 42}]


def test_cleaning_preserves_original_version_and_reports_download():
    client = TestClient(main.app)
    headers = register(client, "Cleaner", "cleaner@example.com")
    uploaded = client.post(
        "/api/datasets",
        headers=headers,
        files={
            "file": (
                "quality.csv",
                b"product,units_sold\nA,1\nA,1\nB,\n",
                "text/csv",
            )
        },
    )
    dataset_id = uploaded.json()["dataset_id"]
    with main.database.SessionLocal() as db:
        original_path = db.get(main.models.Dataset, dataset_id).original_path

    cleaned = client.post(
        f"/api/datasets/{dataset_id}/clean",
        headers=headers,
        json={"missing_values": "fill_mean_mode", "remove_duplicates": True},
    )
    assert cleaned.status_code == 200
    assert cleaned.json()["dataset"]["version"] == 2
    assert cleaned.json()["dataset"]["missing"] == 0
    assert len(main.DATASETS[dataset_id]) == 2
    assert os.path.isfile(original_path)

    versions = client.get(f"/api/datasets/{dataset_id}/versions", headers=headers)
    assert [version["version"] for version in versions.json()["versions"]] == [1, 2]
    original_record = main.database.SessionLocal()
    try:
        dataset = original_record.get(main.models.Dataset, dataset_id)
        assert os.path.isfile(dataset.original_path)
        with open(dataset.original_path, encoding="utf-8") as original_file:
            assert "B," in original_file.read()
    finally:
        original_record.close()

    expected_types = {
        "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv; charset=utf-8",
    }
    for report_type, content_type in expected_types.items():
        created = client.post(
            "/api/reports",
            headers=headers,
            json={"dataset_id": dataset_id, "report_type": report_type},
        )
        assert created.status_code == 200
        downloaded = client.get(created.json()["download_url"], headers=headers)
        assert downloaded.status_code == 200
        assert downloaded.headers["content-type"] == content_type
        assert downloaded.content
    saved_reports = client.get("/api/reports", headers=headers)
    assert len(saved_reports.json()["reports"]) == 3
    assert saved_reports.json()["reports"][0]["dataset_name"] == "quality.csv"
