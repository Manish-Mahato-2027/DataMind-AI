from io import BytesIO
import json
import re

import numpy as np
import pandas as pd
from pypdf import PdfReader
from sklearn.ensemble import IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LinearRegression


def forecast(df: pd.DataFrame, date_column: str, target_column: str, horizon: int) -> dict:
    if date_column not in df.columns or target_column not in df.columns:
        raise ValueError("Choose date and target columns from the dataset.")
    if date_column == target_column:
        raise ValueError("The date and target columns must be different.")

    dates = pd.to_datetime(df[date_column], errors="coerce")
    values = pd.to_numeric(df[target_column], errors="coerce")
    valid = dates.notna() & values.notna() & np.isfinite(values)
    series = pd.DataFrame({"date": dates[valid], "value": values[valid]})
    series = series.sort_values("date").reset_index(drop=True)
    if series["date"].duplicated().any():
        raise ValueError("The date column must contain unique dates.")
    if len(series) < 6:
        raise ValueError("At least 6 valid date and numeric value pairs are required.")

    split = int(len(series) * 0.8)
    split = min(max(split, 3), len(series) - 2)
    positions = np.arange(len(series)).reshape(-1, 1)
    model = LinearRegression().fit(positions[:split], series["value"].iloc[:split])
    validation = model.predict(positions[split:])
    actual = series["value"].to_numpy()[split:]
    mae = float(np.mean(np.abs(actual - validation)))
    rmse = float(np.sqrt(np.mean(np.square(actual - validation))))

    try:
        frequency = pd.infer_freq(series["date"])
    except ValueError:
        frequency = None
    if frequency is None:
        frequency = series["date"].diff().dropna().median()
    if pd.isna(frequency) or (
        isinstance(frequency, pd.Timedelta) and frequency <= pd.Timedelta(0)
    ):
        raise ValueError("Could not infer a positive time interval from the date column.")

    model.fit(positions, series["value"])
    future_positions = np.arange(len(series), len(series) + horizon).reshape(-1, 1)
    try:
        future_dates = pd.date_range(
            start=series["date"].iloc[-1], periods=horizon + 1, freq=frequency
        )[1:]
    except (TypeError, ValueError) as error:
        raise ValueError("Could not infer a usable time interval from the date column.") from error
    return {
        "method": "linear trend",
        "training_rows": split,
        "validation_rows": len(series) - split,
        "mae": mae,
        "rmse": rmse,
        "predictions": [
            {"date": date.isoformat(), "value": float(value)}
            for date, value in zip(future_dates, model.predict(future_positions))
        ],
    }


def detect_anomalies(
    df: pd.DataFrame, columns: list[str] | None = None, contamination: float = 0.05
) -> dict:
    numeric = df.select_dtypes(include="number")
    if columns:
        missing = [column for column in columns if column not in numeric.columns]
        if missing:
            raise ValueError("Select numeric columns only.")
        numeric = numeric[columns]
    if numeric.empty:
        raise ValueError("The dataset needs at least one numeric column.")

    numeric = numeric.replace([np.inf, -np.inf], np.nan)
    valid = numeric.notna().all(axis=1)
    clean = numeric.loc[valid]
    if len(clean) < 20:
        raise ValueError("At least 20 complete numeric rows are required.")

    model = IsolationForest(
        contamination=contamination, n_estimators=100, random_state=42, n_jobs=1
    )
    labels = model.fit_predict(clean)
    scores = -model.decision_function(clean)
    flagged_positions = np.flatnonzero(labels == -1)
    flagged_positions = flagged_positions[np.argsort(scores[flagged_positions])[::-1]]
    row_numbers = np.flatnonzero(valid.to_numpy())
    anomalies = []
    for position in flagged_positions[:200]:
        row_number = int(row_numbers[position])
        row = json.loads(
            df.iloc[[row_number]].to_json(
                orient="records", date_format="iso", default_handler=str
            )
        )[0]
        anomalies.append({
            "row_number": row_number,
            "score": float(scores[position]),
            "values": {
                key: (value.item() if isinstance(value, np.generic) else value)
                for key, value in row.items()
            },
        })
    return {
        "checked_rows": int(len(clean)),
        "excluded_rows": int(len(df) - len(clean)),
        "columns": list(numeric.columns),
        "anomaly_count": int(len(flagged_positions)),
        "anomalies": anomalies,
    }


def extract_document(name: str, raw: bytes) -> list[dict]:
    extension = name.lower().rsplit(".", 1)[-1]
    if extension in {"txt", "md"}:
        pages = [(None, raw.decode("utf-8-sig"))]
    elif extension == "pdf":
        pages = [
            (index + 1, page.extract_text() or "")
            for index, page in enumerate(PdfReader(BytesIO(raw)).pages)
        ]
    else:
        raise ValueError("Upload a .txt, .md or text-based .pdf document.")

    if sum(len(text) for _, text in pages) > 500_000:
        raise ValueError("The extracted document text is larger than 500 KB.")

    chunks = []
    for page, text in pages:
        text = re.sub(r"\s+", " ", text).strip()
        start = 0
        while start < len(text):
            end = min(start + 1200, len(text))
            chunk = text[start:end].strip()
            if chunk:
                chunks.append({"page": page, "text": chunk})
            if end == len(text):
                break
            start = end - 150
    if not chunks:
        raise ValueError("The document contains no extractable text.")
    return chunks


def retrieve(chunks: list[dict], question: str, limit: int = 5) -> list[dict]:
    if not chunks:
        return []
    vectorizer = TfidfVectorizer(max_features=10_000)
    try:
        matrix = vectorizer.fit_transform([chunk["text"] for chunk in chunks])
        query = vectorizer.transform([question])
    except ValueError:
        return []
    scores = (matrix @ query.T).toarray().ravel()
    selected = np.argsort(scores)[::-1]
    results = []
    for index in selected:
        if scores[index] <= 0 or len(results) >= limit:
            break
        results.append({**chunks[index], "score": float(scores[index])})
    return results
