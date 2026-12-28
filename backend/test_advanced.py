from io import BytesIO

import numpy as np
import pandas as pd
import pytest
from PIL import Image
from fastapi.testclient import TestClient

import analytics
import advanced
import main


@pytest.fixture(autouse=True)
def clear_in_memory_data(tmp_path):
    main.database.configure_database("sqlite://")
    main.storage.configure_storage(tmp_path / "data")
    main.DATASETS.clear()
    main.DATASET_INFO.clear()
    main.DOCUMENTS.clear()
    with main.database.SessionLocal() as db:
        user = main.models.User(
            id=1,
            name="Test User",
            email="test@example.com",
            password_hash="test-hash",
        )
        db.add(user)
        db.commit()
    main.app.dependency_overrides[main.auth.get_current_user] = lambda: user
    yield
    main.app.dependency_overrides.clear()


def test_latest_dataset_restores_upload_response():
    client = TestClient(main.app)

    assert client.get("/api/datasets/latest").json() == {"dataset": None}

    uploaded = client.post(
        "/api/datasets",
        files={"file": ("sample.csv", b"category,value\nA,10\nB,20\n", "text/csv")},
    )
    restored = client.get("/api/datasets/latest")

    assert uploaded.status_code == 200
    assert restored.status_code == 200
    assert restored.json()["dataset"] == uploaded.json()


def test_health_reports_backend_and_ai_configuration(monkeypatch):
    client = TestClient(main.app)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "ai_configured": True}
    monkeypatch.setenv("GROQ_API_KEY", "paste_your_key_here")
    assert client.get("/api/health").json()["ai_configured"] is False
    monkeypatch.setenv("GROQ_API_KEY", "replace_with_your_groq_api_key")
    assert client.get("/api/health").json()["ai_configured"] is False


def test_groq_authentication_failure_has_actionable_error(monkeypatch):
    class FakeAuthenticationError(Exception):
        pass

    class FakeCompletions:
        def create(self, **_kwargs):
            raise FakeAuthenticationError()

    class FakeGroq:
        chat = type("Chat", (), {"completions": FakeCompletions()})()

        def __init__(self, **_kwargs):
            pass

    monkeypatch.setattr(main, "AuthenticationError", FakeAuthenticationError)
    monkeypatch.setattr(main, "Groq", FakeGroq)
    monkeypatch.setenv("GROQ_API_KEY", "invalid-key")

    with pytest.raises(main.HTTPException) as error:
        main.ask_llm("system", "question")

    assert error.value.status_code == 502
    assert "Groq rejected GROQ_API_KEY" in error.value.detail


def test_api_root_lists_health_and_docs():
    response = TestClient(main.app).get("/")

    assert response.status_code == 200
    assert response.json() == {
        "message": "DataMind AI API is available.",
        "health_url": "/api/health",
        "docs_url": "/docs",
    }


def test_health_reports_unavailable_database(monkeypatch):
    from sqlalchemy.exc import OperationalError

    def fail_connect():
        raise OperationalError("SELECT 1", {}, RuntimeError("database unavailable"))

    monkeypatch.setattr(main.database.engine, "connect", fail_connect)

    response = TestClient(main.app).get("/api/health")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database is unavailable."


@pytest.mark.parametrize("chart_type", ["bar", "line", "pie"])
def test_chart_endpoint_returns_matplotlib_png(chart_type):
    client = TestClient(main.app)

    response = client.post("/api/charts", json={
        "rows": [
            {"product": "Laptop", "revenue": 5000000},
            {"product": "Mobile", "revenue": 4000000},
            {"product": "Tablet", "revenue": 2250000},
        ],
        "x_column": "product",
        "y_column": "revenue",
        "chart_type": chart_type,
        "currency": True,
    })

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(response.content) > 1000


def test_chart_endpoint_rejects_missing_numeric_values():
    client = TestClient(main.app)

    response = client.post("/api/charts", json={
        "rows": [{"product": "Laptop", "revenue": "not numeric"}],
        "x_column": "product",
        "y_column": "revenue",
    })

    assert response.status_code == 422
    assert "valid numeric value" in response.json()["detail"]


def test_bar_chart_uses_distinct_category_colors():
    response = TestClient(main.app).post("/api/charts", json={
        "rows": [
            {"product": "Laptop", "revenue": 15},
            {"product": "Mobile", "revenue": 10},
            {"product": "Tablet", "revenue": 5},
        ],
        "x_column": "product",
        "y_column": "revenue",
        "chart_type": "bar",
    })

    assert response.status_code == 200
    image = np.asarray(Image.open(BytesIO(response.content)).convert("RGB"))
    assert np.any(np.all(image == [50, 107, 255], axis=2))
    assert np.any(np.all(image == [130, 71, 245], axis=2))


def test_forecast_sorts_dates_and_reports_chronological_metrics():
    df = pd.DataFrame({
        "date": pd.date_range("2025-01-01", periods=12, freq="MS")[::-1],
        "sales": np.arange(12, dtype=float)[::-1] * 10,
    })

    result = advanced.forecast(df, "date", "sales", 2)

    assert result["validation_rows"] >= 2
    assert result["mae"] < 1e-8
    assert [row["date"] for row in result["predictions"]] == [
        "2026-01-01T00:00:00",
        "2026-02-01T00:00:00",
    ]


def test_forecast_rejects_duplicate_dates():
    df = pd.DataFrame({
        "date": pd.to_datetime(["2025-01-01"] * 6),
        "sales": range(6),
    })

    with pytest.raises(ValueError, match="unique dates"):
        advanced.forecast(df, "date", "sales", 1)


def test_anomaly_detection_flags_extreme_row_and_excludes_incomplete_rows():
    df = pd.DataFrame({"value": [10.0] * 39 + [1000.0, np.nan]})

    result = advanced.detect_anomalies(df, ["value"], contamination=0.05)

    assert result["checked_rows"] == 40
    assert result["excluded_rows"] == 1
    assert any(row["row_number"] == 39 for row in result["anomalies"])


def test_document_chunks_can_be_retrieved_with_relevant_text():
    chunks = advanced.extract_document(
        "glossary.txt",
        b"Gross margin is revenue minus cost of goods sold, divided by revenue.",
    )

    results = advanced.retrieve(chunks, "How do you calculate gross margin?")

    assert results
    assert "revenue minus cost of goods sold" in results[0]["text"]


def test_advanced_endpoints_use_uploaded_dataset_and_return_citations(monkeypatch):
    client = TestClient(main.app)
    rows = "\n".join(
        f"2025-{month:02d}-01,{month * 10}" for month in range(1, 13)
    )
    uploaded = client.post(
        "/api/datasets",
        files={"file": ("series.csv", f"date,sales\n{rows}".encode(), "text/csv")},
    )
    assert uploaded.status_code == 200
    dataset_id = uploaded.json()["dataset_id"]

    def fake_chat_llm(system, _user):
        if system.startswith("Write one DuckDB"):
            return "SELECT SUM(sales) AS total FROM data"
        return "Total sales are 780."

    monkeypatch.setattr(
        main,
        "chat_workflow",
        main.workflows.create_chat_graph(fake_chat_llm),
    )
    chat = client.post("/api/chat", json={
        "dataset_id": dataset_id,
        "question": "What are total sales?",
    })
    assert chat.status_code == 200
    assert chat.json()["answer"] == "Total sales are 780."
    assert chat.json()["sql"] == "SELECT SUM(sales) AS total FROM data"
    assert chat.json()["rows"] == [{"total": 780}]
    assert chat.json()["summary"] == {
        "total_rows": 12,
        "average_sales": 65.0,
        "maximum_sales": 120.0,
        "minimum_sales": 10.0,
    }
    assert chat.json()["table"] == {
        "columns": ["total"],
        "rows": [[780]],
        "total_rows": 1,
    }
    assert chat.json()["chart"]["type"] == "none"
    assert chat.json()["insights"] == []
    assert chat.json()["dataset_name"] == "series.csv"
    history = client.get(f"/api/history?dataset_id={dataset_id}")
    assert history.status_code == 200
    assert history.json()["sessions"][0]["messages"][0]["content"] == "What are total sales?"
    assert history.json()["sessions"][0]["messages"][1]["table"] == chat.json()["table"]

    prediction = client.post("/api/predictions", json={
        "dataset_id": dataset_id,
        "date_column": "date",
        "target_column": "sales",
        "horizon": 2,
    })
    assert prediction.status_code == 200
    assert len(prediction.json()["predictions"]) == 2

    document = client.post(
        f"/api/documents/{dataset_id}",
        files={"file": ("glossary.txt", b"Gross margin is revenue minus costs.", "text/plain")},
    )
    assert document.status_code == 200
    monkeypatch.setattr(
        main,
        "rag_workflow",
        main.workflows.create_rag_graph(
            lambda _system, _user: "See [glossary.txt]."
        ),
    )
    response = client.post("/api/rag", json={
        "dataset_id": dataset_id,
        "question": "What is gross margin?",
    })
    assert response.status_code == 200
    assert response.json()["sources"][0]["citation"] == "glossary.txt"


def test_chat_returns_structured_chart_and_separates_markdown_insights(monkeypatch):
    client = TestClient(main.app)
    uploaded = client.post(
        "/api/datasets",
        files={
            "file": (
                "housing.csv",
                b"bedrooms,price\n1,100000\n2,200000\n2,300000\n",
                "text/csv",
            )
        },
    )
    dataset_id = uploaded.json()["dataset_id"]

    def fake_chat_llm(system, _user):
        if system.startswith("Write one DuckDB"):
            return "SELECT bedrooms, AVG(price) AS average_price FROM data GROUP BY bedrooms ORDER BY bedrooms"
        return "Average prices increase across these bedroom groups.\n- Two-bedroom homes average more than one-bedroom homes."

    monkeypatch.setattr(
        main,
        "chat_workflow",
        main.workflows.create_chat_graph(fake_chat_llm),
    )
    response = client.post("/api/chat", json={
        "dataset_id": dataset_id,
        "question": "Compare average price by bedrooms.",
    })

    assert response.status_code == 200
    result = response.json()
    assert result["answer"] == "Average prices increase across these bedroom groups."
    assert result["summary"] == {
        "total_rows": 3,
        "average_price": 200000.0,
        "maximum_price": 300000.0,
        "minimum_price": 100000.0,
    }
    assert result["table"] == {
        "columns": ["bedrooms", "average_price"],
        "rows": [[1, 100000.0], [2, 250000.0]],
        "total_rows": 2,
    }
    assert result["chart"]["type"] == "bar"
    assert result["chart"]["x"] == [1, 2]
    assert result["chart"]["y"] == [100000.0, 250000.0]
    assert result["insights"] == ["Two-bedroom homes average more than one-bedroom homes."]


@pytest.mark.parametrize(
    ("rows", "question", "expected_type"),
    [
        (
            [{"month": "2025-01-01", "sales": 10}, {"month": "2025-02-01", "sales": 20}],
            "Show sales over time",
            "line",
        ),
        (
            [{"segment": "A", "sales": 10}, {"segment": "B", "sales": 20}],
            "Show sales distribution by segment",
            "pie",
        ),
        (
            [{"height": 150, "price": 100}, {"height": 180, "price": 150}],
            "Compare height and price",
            "scatter",
        ),
    ],
)
def test_analysis_chart_selects_a_visualization_for_result_shape(rows, question, expected_type):
    assert main._analysis_chart(rows, question)["type"] == expected_type


def test_analysis_normalizes_json_answer_and_extracts_insights():
    answer = main._normalize_analysis_text(
        '{"answer":"Sales increased.","insights":["February was the highest month."]}'
    )

    assert "{" not in answer
    assert main._analysis_answer(answer, main._analysis_insights(answer)) == "Sales increased."
    assert main._analysis_insights(answer) == ["February was the highest month."]


def test_dataset_profile_includes_full_dataset_revenue_and_category_metrics():
    client = TestClient(main.app)
    rows = "\n".join(["A,1,10"] * 10 + ["B,1,1000"])

    response = client.post(
        "/api/datasets",
        files={"file": ("sales.csv", f"product,units_sold,price\n{rows}".encode(), "text/csv")},
    )

    assert response.status_code == 200
    overview = response.json()["overview"]
    assert overview["revenue"]["total"] == 1100
    assert overview["revenue"]["derived"] is True
    assert overview["revenue"]["top_category"] == "B"
    assert overview["units"]["total"] == 11
    assert overview["categories"][0]["revenue"] == 1000

def test_dataset_profile_keeps_distribution_total_when_grouping_many_categories():
    df = pd.DataFrame({"product": [f"P{i}" for i in range(12)], "revenue": range(1, 13)})

    overview = analytics.profile(df)["overview"]

    assert len(overview["categories"]) == 10
    assert overview["categories"][-1]["label"] == "Other categories"
    assert sum(group["revenue"] for group in overview["categories"]) == 78

def test_anomaly_endpoint_rejects_small_dataset():
    client = TestClient(main.app)
    values = "\n".join(["10"] * 39 + ["1000"])
    complete = client.post(
        "/api/datasets",
        files={"file": ("complete.csv", f"value\n{values}".encode(), "text/csv")},
    )
    response = client.post(
        "/api/anomalies",
        json={"dataset_id": complete.json()["dataset_id"]},
    )
    assert response.status_code == 200
    assert "anomaly_count" in response.json()

    uploaded = client.post(
        "/api/datasets",
        files={"file": ("small.csv", b"value\n1\n2\n3\n", "text/csv")},
    )
    dataset_id = uploaded.json()["dataset_id"]

    response = client.post("/api/anomalies", json={"dataset_id": dataset_id})

    assert response.status_code == 422
