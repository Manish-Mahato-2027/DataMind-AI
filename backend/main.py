import json
import os
import re
import uuid
from io import BytesIO
from typing import Any, Literal
from xml.sax.saxutils import escape

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from groq import AuthenticationError, Groq
from pydantic import BaseModel, EmailStr, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table as PdfTable, TableStyle
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

import advanced
import analytics
import auth
import charts
import database
import models
import storage
import vector_store
import workflows
import pandas as pd

load_dotenv()
auth.validate_config()
if os.getenv("APP_ENV", "development").lower() == "production" and not vector_store.available():
    raise RuntimeError("ChromaDB must be available in production deployments.")
database.init_database()
app = FastAPI(title="DataMind AI")


@app.get("/")
def api_root():
    return {
        "message": "DataMind AI API is available.",
        "health_url": "/api/health",
        "docs_url": "/docs",
    }


origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# DataFrames are a cache only; SQL metadata and uploaded file versions are durable.
DATASETS: dict[str, Any] = {}
DATASET_INFO: dict[str, dict] = {}
DOCUMENTS: dict[str, list[dict]] = {}


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class Question(BaseModel):
    dataset_id: str
    question: str = Field(min_length=3, max_length=500)


class DatasetRequest(BaseModel):
    dataset_id: str


class ForecastRequest(BaseModel):
    dataset_id: str
    date_column: str
    target_column: str
    horizon: int = Field(default=7, ge=1, le=90)


class AnomalyRequest(BaseModel):
    dataset_id: str
    columns: list[str] = Field(default_factory=list, max_length=20)
    contamination: float = Field(default=0.05, gt=0, le=0.2)


class RagQuestion(BaseModel):
    dataset_id: str
    question: str = Field(min_length=3, max_length=500)


class ChartRequest(BaseModel):
    rows: list[dict[str, Any]] = Field(min_length=1, max_length=500)
    x_column: str
    y_column: str
    chart_type: Literal["bar", "line", "pie"] = "bar"
    currency: bool = False


class VisualizationRequest(BaseModel):
    category_column: str | None = None
    metric: str | None = None


class CleaningRequest(BaseModel):
    missing_values: Literal["keep", "drop_rows", "fill_mean_mode", "fill_value"] = "keep"
    remove_duplicates: bool = False
    fill_value: str = Field(default="", max_length=200)


class ReportRequest(BaseModel):
    dataset_id: str
    report_type: Literal["pdf", "xlsx", "csv"] = "pdf"


def _json_dataset(dataset: models.Dataset) -> dict:
    profile = json.loads(dataset.profile_json)
    return {
        "dataset_id": dataset.id,
        "name": dataset.file_name,
        "version": dataset.current_version,
        **profile,
    }


def _owned_dataset(db: Session, user: models.User, dataset_id: str) -> models.Dataset:
    dataset = db.scalar(
        select(models.Dataset).where(
            models.Dataset.id == dataset_id,
            models.Dataset.user_id == user.id,
        )
    )
    if dataset is None:
        raise HTTPException(404, "Dataset not found.")
    return dataset


def _dataset_frame(
    db: Session, user: models.User, dataset_id: str
) -> tuple[models.Dataset, Any]:
    dataset = _owned_dataset(db, user, dataset_id)
    frame = DATASETS.get(dataset_id)
    if frame is None:
        try:
            frame = storage.load_frame(dataset.current_path)
        except (OSError, ValueError) as error:
            raise HTTPException(410, "The stored dataset file is unavailable.") from error
        DATASETS[dataset_id] = frame
    return dataset, frame


def _bearer_response(user: models.User) -> dict:
    return {
        "access_token": auth.create_access_token(user.id),
        "token_type": "bearer",
        "user": {"id": user.id, "name": user.name, "email": user.email},
    }


def _history_message(message: models.Message) -> dict:
    stored = json.loads(message.rows_json) if message.rows_json else []
    analysis = stored if isinstance(stored, dict) else {}
    rows = analysis.get("rows", []) if analysis else stored
    result = {
        "role": message.role,
        "content": message.content,
        "question": message.content if message.role == "user" else None,
        "answer": message.content if message.role == "assistant" else None,
        "sql": message.sql,
        "rows": rows,
    }
    if analysis:
        result.update({
            "summary": analysis.get("summary", {}),
            "table": analysis.get("table", {}),
            "chart": analysis.get("chart", {}),
            "insights": analysis.get("insights", []),
        })
    return result


def _analysis_summary(frame: pd.DataFrame) -> dict:
    summary = {"total_rows": int(len(frame))}
    numeric_columns = list(frame.select_dtypes(include="number").columns)
    if not numeric_columns:
        return summary

    primary = next(
        (
            column for column in numeric_columns
            if re.search(r"(^|_)(price|cost|amount|revenue|sales|value)($|_)", re.sub(r"[^a-z0-9]+", "_", str(column).lower()).strip("_"))
        ),
        numeric_columns[0],
    )
    values = pd.to_numeric(frame[primary], errors="coerce").dropna()
    if values.empty:
        return summary

    normalized = re.sub(r"[^a-z0-9]+", "_", str(primary).lower()).strip("_")
    suffix = "price" if re.search(r"(^|_)price($|_)", normalized) else normalized
    summary[f"average_{suffix}"] = float(values.mean())
    summary[f"maximum_{suffix}"] = float(values.max())
    summary[f"minimum_{suffix}"] = float(values.min())
    return summary


def _analysis_chart(rows: list[dict], question: str) -> dict:
    empty = {"type": "none", "x": [], "y": []}
    if not rows:
        return empty

    result = pd.DataFrame(rows)
    numeric = [
        column for column in result.columns
        if pd.api.types.is_numeric_dtype(result[column])
    ]
    categories = [column for column in result.columns if column not in numeric]
    if categories and numeric:
        x_column, y_column = categories[0], numeric[0]
        chart_type = "bar"
        x_values = result[x_column]
        date_like = x_values.astype(str).str.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}")
        parsed_dates = pd.to_datetime(x_values[date_like], errors="coerce")
        if len(x_values) and date_like.mean() >= 0.8 and parsed_dates.notna().mean() >= 0.8:
            chart_type = "line"
        elif (
            re.search(r"\b(share|proportion|distribution|composition|percentage|breakdown)\b", question, re.I)
            and len(result) <= 12
            and (pd.to_numeric(result[y_column], errors="coerce") >= 0).all()
        ):
            chart_type = "pie"
        limit = 100 if chart_type == "line" else 30
        points = analytics.records(result[[x_column, y_column]].head(limit))
        return {
            "type": chart_type,
            "x": [point[x_column] for point in points],
            "y": [point[y_column] for point in points],
            "x_label": str(x_column),
            "y_label": str(y_column),
        }

    if len(numeric) >= 2:
        dimension = next(
            (
                column for column in numeric
                if re.search(rf"\bby\s+{re.escape(str(column))}\b", question, re.I)
            ),
            None,
        )
        if dimension is not None:
            measure = next(column for column in numeric if column != dimension)
            points = analytics.records(result[[dimension, measure]].head(30))
            pie_requested = re.search(
                r"\b(share|proportion|distribution|composition|percentage|breakdown)\b",
                question,
                re.I,
            )
            values = pd.to_numeric(result[measure], errors="coerce")
            return {
                "type": (
                    "pie"
                    if pie_requested and len(result) <= 12 and (values >= 0).all()
                    else "bar"
                ),
                "x": [point[dimension] for point in points],
                "y": [point[measure] for point in points],
                "x_label": str(dimension),
                "y_label": str(measure),
            }
        points = analytics.records(result[[numeric[0], numeric[1]]].head(100))
        return {
            "type": "scatter",
            "x": [point[numeric[0]] for point in points],
            "y": [point[numeric[1]] for point in points],
            "x_label": str(numeric[0]),
            "y_label": str(numeric[1]),
        }
    return empty


def _normalize_analysis_text(answer: str) -> str:
    try:
        content = json.loads(answer)
    except json.JSONDecodeError:
        return answer
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(f"- {item}" for item in content)
    if not isinstance(content, dict):
        return answer

    intro = next(
        (
            content[key].strip()
            for key in ("answer", "summary", "text")
            if isinstance(content.get(key), str) and content[key].strip()
        ),
        "",
    )
    lines = [intro] if intro else []
    insights = content.get("insights")
    if isinstance(insights, list):
        lines.extend(f"- {insight}" for insight in insights if isinstance(insight, str) and insight.strip())
    if not lines:
        lines.extend(
            f"- **{str(key).replace('_', ' ').replace('-', ' ').title()}:** {value}"
            for key, value in content.items()
            if isinstance(value, (str, int, float, bool))
        )
    return "\n".join(lines) if lines else "The AI response contained no readable summary."


def _analysis_insights(answer: str) -> list[str]:
    return [
        re.sub(r"^(?:[-*•]|\d+[.)])\s+", "", line).strip()
        for line in answer.splitlines()
        if re.match(r"^\s*(?:[-*•]|\d+[.)])\s+", line)
    ][:5]


def _analysis_answer(answer: str, insights: list[str]) -> str:
    if not insights:
        return answer
    remaining = [
        line for line in answer.splitlines()
        if not re.match(r"^\s*(?:[-*•]|\d+[.)])\s+", line)
    ]
    return "\n".join(remaining).strip()


def _groq_api_key() -> str:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if key.lower().startswith(("replace_with_", "paste_your_")):
        return ""
    return key


@app.get("/api/health")
def health():
    try:
        with database.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise HTTPException(503, "Database is unavailable.") from error
    return {
        "status": "ok",
        "ai_configured": bool(_groq_api_key()),
    }


@app.post("/auth/register", status_code=201)
@app.post("/api/auth/register", status_code=201)
def register(request: RegisterRequest, db: Session = Depends(database.get_db)):
    email = str(request.email).strip().lower()
    name = request.name.strip()
    if not name:
        raise HTTPException(422, "Name must contain at least one non-space character.")
    if db.scalar(select(models.User.id).where(models.User.email == email)) is not None:
        raise HTTPException(409, "An account with this email already exists.")
    user = models.User(
        name=name,
        email=email,
        password_hash=auth.hash_password(request.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _bearer_response(user)


@app.post("/auth/login")
@app.post("/api/auth/login")
def login(request: LoginRequest, db: Session = Depends(database.get_db)):
    user = db.scalar(
        select(models.User).where(models.User.email == str(request.email).strip().lower())
    )
    if user is None or not auth.verify_password(request.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect.")
    return _bearer_response(user)


@app.get("/auth/me")
@app.get("/api/auth/me")
def current_account(user: models.User = Depends(auth.get_current_user)):
    return {"id": user.id, "name": user.name, "email": user.email}


chat_workflow = workflows.create_chat_graph(
    lambda system, prompt: ask_llm(system, prompt)
)
rag_workflow = workflows.create_rag_graph(
    lambda system, prompt: ask_llm(system, prompt),
    retrieve=vector_store.retrieve,
)


def ask_llm(system: str, user: str) -> str:
    key = _groq_api_key()
    if not key:
        raise HTTPException(503, "Add a valid GROQ_API_KEY to the backend environment and restart.")
    try:
        reply = Groq(api_key=key, timeout=30).chat.completions.create(
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            temperature=0,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
    except AuthenticationError as error:
        raise HTTPException(
            502,
            "Groq rejected GROQ_API_KEY. Check that the backend environment has a valid, active API key, then restart or redeploy.",
        ) from error
    except Exception as error:
        raise HTTPException(502, f"The AI service failed ({type(error).__name__}).") from error
    return reply.choices[0].message.content.strip()


@app.post("/datasets/upload")
@app.post("/api/datasets/upload")
@app.post("/api/datasets")
def upload(
    file: UploadFile = File(...),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    raw = file.file.read(10_000_001)
    if len(raw) > 10_000_000:
        raise HTTPException(413, "The file is larger than 10 MB.")
    try:
        frame = analytics.load(file.filename or "", raw)
        profile = analytics.profile(frame)
    except Exception as error:
        raise HTTPException(400, f"Could not read the file: {error}") from error

    dataset_id = str(uuid.uuid4())
    filename, path = storage.save_upload(user.id, file.filename or "", raw)
    dataset = models.Dataset(
        id=dataset_id,
        user_id=user.id,
        file_name=filename,
        original_path=path,
        current_path=path,
        profile_json=json.dumps(profile, allow_nan=False),
    )
    dataset.versions.append(
        models.DatasetVersion(dataset_id=dataset_id, version=1, file_path=path)
    )
    db.add(dataset)
    db.commit()
    DATASETS[dataset_id] = frame
    result = _json_dataset(dataset)
    DATASET_INFO[dataset_id] = result
    return result


@app.get("/datasets")
@app.get("/api/datasets")
def list_datasets(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    datasets = db.scalars(
        select(models.Dataset)
        .where(models.Dataset.user_id == user.id)
        .order_by(models.Dataset.updated_at.desc())
    )
    return {"datasets": [_json_dataset(dataset) for dataset in datasets]}


@app.get("/datasets/latest")
@app.get("/api/datasets/latest")
def latest_dataset(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    latest = db.scalar(
        select(models.Dataset)
        .where(models.Dataset.user_id == user.id)
        .order_by(models.Dataset.updated_at.desc())
        .limit(1)
    )
    return {"dataset": _json_dataset(latest) if latest else None}


@app.get("/datasets/{dataset_id}/preview")
@app.get("/api/datasets/{dataset_id}/preview")
def preview_dataset(
    dataset_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    dataset, frame = _dataset_frame(db, user, dataset_id)
    return {"dataset": _json_dataset(dataset), "preview": analytics.records(frame.head(100))}


@app.post("/datasets/{dataset_id}/visualization")
@app.post("/api/datasets/{dataset_id}/visualization")
def dataset_visualization(
    dataset_id: str,
    request: VisualizationRequest,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    dataset, frame = _dataset_frame(db, user, dataset_id)
    options = analytics.visualization_options(frame)
    category_names = [item["name"] for item in options["category_columns"]]
    category_column = request.category_column
    if category_column is None:
        profile = json.loads(dataset.profile_json)
        default_category = profile.get("category_column")
        category_column = (
            default_category if default_category in category_names
            else category_names[0] if category_names else None
        )
    if category_column is None:
        return {
            **options,
            "category_column": None,
            "metric": None,
            "metric_label": None,
            "rows": [],
            "recommendation": None,
            "recommendation_reason": "No category field with 2 to 500 distinct values is available.",
            "is_temporal": False,
            "pie_eligible": False,
        }

    metric_values = [item["value"] for item in options["metrics"]]
    metric = request.metric
    if metric is None:
        metric = (
            "__revenue__" if "__revenue__" in metric_values
            else next((value for value in metric_values if value != "__records__"), "__records__")
        )
    try:
        rows, metric_label, is_temporal, pie_eligible, recommendation, reason = (
            analytics.visualization_rows(frame, category_column, metric)
        )
    except (KeyError, ValueError) as error:
        raise HTTPException(422, str(error)) from error
    return {
        **options,
        "category_column": category_column,
        "metric": metric,
        "metric_label": metric_label,
        "rows": rows,
        "recommendation": recommendation,
        "recommendation_reason": reason,
        "is_temporal": is_temporal,
        "pie_eligible": pie_eligible,
    }


@app.post("/datasets/{dataset_id}/clean")
@app.post("/api/datasets/{dataset_id}/clean")
def clean_dataset(
    dataset_id: str,
    request: CleaningRequest,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    dataset, current = _dataset_frame(db, user, dataset_id)
    cleaned = current.copy(deep=True)
    log = []
    if request.missing_values == "drop_rows":
        before = len(cleaned)
        cleaned = cleaned.dropna()
        log.append({"action": "drop_rows_with_missing_values", "rows_removed": before - len(cleaned)})
    elif request.missing_values == "fill_mean_mode":
        for column in cleaned.columns[cleaned.isna().any()].tolist():
            if cleaned[column].isna().sum() == 0:
                continue
            if pd.api.types.is_numeric_dtype(cleaned[column]):
                fill = cleaned[column].mean()
                if fill == fill:
                    cleaned[column] = cleaned[column].fillna(fill)
            else:
                mode = cleaned[column].mode(dropna=True)
                if not mode.empty:
                    cleaned[column] = cleaned[column].fillna(mode.iloc[0])
        log.append({"action": "fill_numeric_mean_and_categorical_mode"})
    elif request.missing_values == "fill_value":
        cleaned = cleaned.fillna(request.fill_value)
        log.append({"action": "fill_missing_values", "value": request.fill_value})
    if request.remove_duplicates:
        before = len(cleaned)
        cleaned = cleaned.drop_duplicates()
        log.append({"action": "remove_duplicate_rows", "rows_removed": before - len(cleaned)})
    if not log:
        raise HTTPException(422, "Choose at least one cleaning action before applying changes.")
    if cleaned.empty:
        raise HTTPException(422, "Cleaning would remove every row; no version was created.")

    raw = cleaned.to_csv(index=False).encode("utf-8")
    if len(raw) > 10_000_000:
        raise HTTPException(413, "The cleaned dataset is larger than 10 MB.")
    path = storage.save_cleaned(user.id, raw)
    next_version = dataset.current_version + 1
    dataset.current_path = path
    dataset.current_version = next_version
    dataset.profile_json = json.dumps(analytics.profile(cleaned), allow_nan=False)
    dataset.versions.append(
        models.DatasetVersion(
            dataset_id=dataset.id,
            version=next_version,
            file_path=path,
            cleaning_log=json.dumps(log),
        )
    )
    db.commit()
    DATASETS[dataset_id] = cleaned
    result = _json_dataset(dataset)
    DATASET_INFO[dataset_id] = result
    return {"dataset": result, "cleaning_log": log}


@app.get("/api/datasets/{dataset_id}/versions")
def dataset_versions(
    dataset_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    dataset = _owned_dataset(db, user, dataset_id)
    return {
        "versions": [
            {
                "version": version.version,
                "created_at": version.created_at.isoformat(),
                "cleaning_log": json.loads(version.cleaning_log),
            }
            for version in dataset.versions
        ]
    }


@app.post("/api/analysis/eda")
@app.post("/analysis/eda")
def eda(
    request: DatasetRequest,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    _, frame = _dataset_frame(db, user, request.dataset_id)
    return analytics.profile(frame)


@app.post("/visualizations", response_class=Response)
@app.post("/api/visualizations", response_class=Response)
@app.post("/api/charts", response_class=Response)
def render_chart(
    request: ChartRequest,
    user: models.User = Depends(auth.get_current_user),
):
    try:
        image = charts.render_chart(
            request.rows,
            request.x_column,
            request.y_column,
            request.chart_type,
            request.currency,
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return Response(
        content=image,
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/chat")
@app.post("/chat")
def chat(
    request: Question,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    dataset, frame = _dataset_frame(db, user, request.dataset_id)
    try:
        result = chat_workflow.invoke({"df": frame, "question": request.question})
    except workflows.QueryExecutionError as error:
        raise HTTPException(422, f"The query could not run: {error}") from error
    session = db.scalar(
        select(models.ChatSession)
        .where(
            models.ChatSession.user_id == user.id,
            models.ChatSession.dataset_id == dataset.id,
        )
        .order_by(models.ChatSession.updated_at.desc())
        .limit(1)
    )
    if session is None:
        session = models.ChatSession(
            id=str(uuid.uuid4()),
            user_id=user.id,
            dataset_id=dataset.id,
            title=request.question[:200],
        )
        db.add(session)
        db.flush()
    summary = _analysis_summary(frame)
    chart = _analysis_chart(result["rows"], request.question)
    normalized_answer = _normalize_analysis_text(result["answer"])
    insights = _analysis_insights(normalized_answer)
    answer = _analysis_answer(normalized_answer, insights)
    columns = result.get("columns", list(result["rows"][0]) if result["rows"] else [])
    table = {
        "columns": columns,
        "rows": [[row.get(column) for column in columns] for row in result["rows"][:10]],
        "total_rows": len(result["rows"]),
    }
    structured_result = {
        "rows": result["rows"],
        "answer": answer,
        "summary": summary,
        "table": table,
        "chart": chart,
        "insights": insights,
    }
    session.messages.extend(
        [
            models.Message(role="user", content=request.question),
            models.Message(
                role="assistant",
                content=answer,
                sql=result["sql"],
                rows_json=json.dumps(structured_result, allow_nan=False),
            ),
        ]
    )
    db.commit()
    return {
        "answer": answer,
        "sql": result["sql"],
        "rows": result["rows"],
        "summary": summary,
        "table": table,
        "chart": chart,
        "insights": insights,
        "dataset_name": dataset.file_name,
        "session_id": session.id,
    }


@app.get("/history")
@app.get("/api/history")
def history(
    dataset_id: str | None = None,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    statement = select(models.ChatSession).where(models.ChatSession.user_id == user.id)
    if dataset_id:
        _owned_dataset(db, user, dataset_id)
        statement = statement.where(models.ChatSession.dataset_id == dataset_id)
    sessions = db.scalars(statement.order_by(models.ChatSession.updated_at.desc()))
    return {
        "sessions": [
            {
                "session_id": session.id,
                "dataset_id": session.dataset_id,
                "title": session.title,
                "messages": [_history_message(message) for message in session.messages],
            }
            for session in sessions
        ]
    }


@app.post("/api/predictions")
@app.post("/predictions")
def predict(
    request: ForecastRequest,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    _, frame = _dataset_frame(db, user, request.dataset_id)
    try:
        return advanced.forecast(
            frame, request.date_column, request.target_column, request.horizon
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/api/anomalies")
def anomalies(
    request: AnomalyRequest,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    _, frame = _dataset_frame(db, user, request.dataset_id)
    try:
        return advanced.detect_anomalies(
            frame, request.columns or None, request.contamination
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/api/documents/{dataset_id}")
def upload_document(
    dataset_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    _owned_dataset(db, user, dataset_id)
    raw = file.file.read(10_000_001)
    if len(raw) > 10_000_000:
        raise HTTPException(413, "The file is larger than 10 MB.")
    try:
        chunks = advanced.extract_document(file.filename or "", raw)
    except (UnicodeDecodeError, ValueError) as error:
        raise HTTPException(400, str(error)) from error
    except Exception as error:
        raise HTTPException(400, f"Could not read the document: {type(error).__name__}.") from error

    document_id = str(uuid.uuid4())
    for index, chunk in enumerate(chunks, 1):
        citation = file.filename or "document"
        if chunk["page"] is not None:
            citation += f", page {chunk['page']}"
        chunk.update({
            "document_id": document_id,
            "source": file.filename or "document",
            "citation": citation,
            "chunk": index,
        })
    db.add(
        models.Document(
            id=document_id,
            dataset_id=dataset_id,
            file_name=file.filename or "document",
            chunks_json=json.dumps(chunks, allow_nan=False),
        )
    )
    db.commit()
    vector_store.upsert_chunks(dataset_id, chunks)
    DOCUMENTS[dataset_id] = (
        DOCUMENTS.get(dataset_id, [])
        + chunks
    )
    return {"document_id": document_id, "name": file.filename, "chunks": len(chunks)}


@app.post("/api/rag")
def rag(
    request: RagQuestion,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    _owned_dataset(db, user, request.dataset_id)
    document_rows = db.scalars(
        select(models.Document).where(models.Document.dataset_id == request.dataset_id)
    )
    chunks = [chunk for document in document_rows for chunk in json.loads(document.chunks_json)]
    result = rag_workflow.invoke({
        "dataset_id": request.dataset_id,
        "chunks": chunks,
        "question": request.question,
    })
    if not result["matches"]:
        raise HTTPException(
            422, "No relevant text found. Upload a document with matching content."
        )
    return {
        "answer": result["answer"],
        "sources": [
            {"citation": chunk["citation"], "score": chunk["score"]}
            for chunk in result["matches"]
        ],
    }


def _build_report(frame, report_type: str, profile: dict) -> bytes:
    if report_type == "csv":
        return frame.to_csv(index=False).encode("utf-8")
    if report_type == "xlsx":
        output = BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            frame.to_excel(writer, sheet_name="Dataset", index=False)
            pd.DataFrame([{
                "rows": profile["rows"],
                "columns": len(profile["columns"]),
                "missing_values": profile["missing"],
                "duplicate_rows": profile["duplicates"],
            }]).to_excel(writer, sheet_name="Summary", index=False)
        return output.getvalue()

    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=letter)
    styles = getSampleStyleSheet()
    content = [
        Paragraph("DataMind AI — Dataset Report", styles["Title"]),
        Spacer(1, 12),
        Paragraph(f"Rows: {profile['rows']} · Columns: {len(profile['columns'])}", styles["BodyText"]),
        Paragraph(f"Missing values: {profile['missing']} · Duplicate rows: {profile['duplicates']}", styles["BodyText"]),
        Spacer(1, 12),
    ]
    columns = list(frame.columns[:8])
    values = [[Paragraph(escape(str(column)), styles["BodyText"]) for column in columns]]
    for _, row in frame[columns].head(50).iterrows():
        values.append([
            Paragraph(escape(str(value))[:500], styles["BodyText"])
            for value in row.tolist()
        ])
    table = PdfTable(values, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dce6f7")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#aab7ca")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7fb")]),
    ]))
    content.append(table)
    document.build(content)
    return output.getvalue()


@app.post("/reports")
@app.post("/api/reports")
def create_report(
    request: ReportRequest,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    dataset, frame = _dataset_frame(db, user, request.dataset_id)
    profile = json.loads(dataset.profile_json)
    report_id = str(uuid.uuid4())
    raw = _build_report(frame, request.report_type, profile)
    path = storage.save_report(user.id, report_id, request.report_type, raw)
    report = models.Report(
        id=report_id,
        user_id=user.id,
        dataset_id=dataset.id,
        report_type=request.report_type,
        file_path=path,
    )
    db.add(report)
    db.commit()
    return {
        "report_id": report.id,
        "dataset_id": dataset.id,
        "dataset_name": dataset.file_name,
        "report_type": report.report_type,
        "download_url": f"/api/reports/{report.id}/download",
        "created_at": report.created_at.isoformat(),
    }


@app.get("/api/reports")
def list_reports(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    reports = db.execute(
        select(models.Report, models.Dataset.file_name)
        .join(models.Dataset, models.Report.dataset_id == models.Dataset.id)
        .where(models.Report.user_id == user.id)
        .order_by(models.Report.created_at.desc())
    ).all()
    return {
        "reports": [
            {
                "report_id": report.id,
                "dataset_id": report.dataset_id,
                "dataset_name": dataset_name,
                "report_type": report.report_type,
                "download_url": f"/api/reports/{report.id}/download",
                "created_at": report.created_at.isoformat(),
            }
            for report, dataset_name in reports
        ]
    }


@app.get("/api/reports/{report_id}/download")
def download_report(
    report_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(auth.get_current_user),
):
    report = db.scalar(
        select(models.Report).where(
            models.Report.id == report_id,
            models.Report.user_id == user.id,
        )
    )
    if report is None:
        raise HTTPException(404, "Report not found.")
    if not os.path.isfile(report.file_path):
        raise HTTPException(410, "The report file is unavailable.")
    media_types = {
        "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv",
    }
    return FileResponse(
        report.file_path,
        media_type=media_types[report.report_type],
        filename=f"datamind-report.{report.report_type}",
    )
