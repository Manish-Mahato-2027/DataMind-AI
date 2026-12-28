import io, json, re, threading
import duckdb
import pandas as pd

def load(name: str, raw: bytes) -> pd.DataFrame:
    ext = name.lower().rsplit(".", 1)[-1]
    readers = {"csv": pd.read_csv, "xlsx": pd.read_excel, "json": pd.read_json}
    if ext not in readers:
        raise ValueError("Upload a .csv, .xlsx or .json file.")
    df = readers[ext](io.BytesIO(raw))
    if df.empty or len(df.columns) > 100 or len(df) > 200_000:
        raise ValueError("The file needs 1–200,000 rows and at most 100 columns.")
    df.columns = [str(c).strip() for c in df.columns]
    return df

def records(df: pd.DataFrame) -> list:
    return json.loads(df.to_json(orient="records", date_format="iso"))


def _revenue_metric(df: pd.DataFrame):
    normalized = {
        column: re.sub(r"[^a-z0-9]+", "_", str(column).lower()).strip("_")
        for column in df.columns
    }
    units_column = next(
        (column for column, name in normalized.items()
         if re.search(r"(^|_)(units?_sold|quantity|qty|volume)($|_)", name)),
        None,
    )
    revenue_column = next(
        (column for column, name in normalized.items()
         if re.search(r"(^|_)(revenue|sales_amount|total_sales|gross_sales)($|_)", name)),
        None,
    )
    price_column = next(
        (column for column, name in normalized.items()
         if re.search(r"(^|_)(unit_price|price|rate)($|_)", name)),
        None,
    )
    if revenue_column:
        values = pd.to_numeric(df[revenue_column], errors="coerce").fillna(0)
        return values, str(revenue_column), False, revenue_column
    if units_column and price_column and units_column != price_column:
        values = (
            pd.to_numeric(df[units_column], errors="coerce").fillna(0)
            * pd.to_numeric(df[price_column], errors="coerce").fillna(0)
        )
        return values, "Estimated revenue", True, None
    return None, None, False, None


def visualization_options(df: pd.DataFrame) -> dict:
    categories = []
    for column in df.columns:
        if pd.api.types.is_numeric_dtype(df[column].dtype):
            continue
        count = int(df[column].nunique(dropna=False))
        if 2 <= count <= 500:
            categories.append({
                "name": str(column),
                "unique_values": count,
                "is_temporal": _is_temporal(df[column], str(column)),
            })

    metrics = [{"value": "__records__", "label": "Records"}]
    revenue_values, revenue_label, derived_revenue, revenue_column = _revenue_metric(df)
    for column in df.select_dtypes(include="number").columns:
        if revenue_column is not None and column == revenue_column:
            continue
        metrics.append({"value": f"column:{column}", "label": str(column)})
    if revenue_values is not None:
        metrics.insert(1, {
            "value": "__revenue__",
            "label": revenue_label,
        })

    return {"category_columns": categories, "metrics": metrics}


def _is_temporal(values: pd.Series, column_name: str) -> bool:
    if pd.api.types.is_datetime64_any_dtype(values.dtype):
        return True
    if not re.search(r"date|time|month|year|timestamp", column_name, re.IGNORECASE):
        return False
    parsed = pd.to_datetime(values, errors="coerce", utc=True)
    return int(parsed.notna().sum()) >= max(2, int(len(values) * 0.8))


def visualization_rows(
    df: pd.DataFrame, category_column: str, metric: str
) -> tuple[list[dict], str, bool, bool, str, str]:
    options = visualization_options(df)
    category = next(
        (item for item in options["category_columns"] if item["name"] == category_column),
        None,
    )
    if category is None:
        raise ValueError("Choose a category field with 2 to 500 distinct values.")
    metric_option = next(
        (item for item in options["metrics"] if item["value"] == metric),
        None,
    )
    if metric_option is None:
        raise ValueError("Choose a numeric metric available in this dataset.")

    revenue_values, _, _, _ = _revenue_metric(df)
    if metric == "__records__":
        metric_values = pd.Series(1, index=df.index, dtype="int64")
    elif metric == "__revenue__":
        metric_values = revenue_values
    else:
        column = metric.removeprefix("column:")
        metric_values = pd.to_numeric(df[column], errors="coerce").fillna(0)

    labels = df[category_column].astype("string").fillna("Missing")
    grouped = pd.DataFrame({"category": labels, "value": metric_values}).groupby(
        "category", sort=False, dropna=False
    )["value"].sum()
    rows = [
        {category_column: str(label), "value": _json_number(value)}
        for label, value in grouped.items()
    ]
    is_temporal = category["is_temporal"]
    if is_temporal:
        rows.sort(
            key=lambda row: pd.to_datetime(row[category_column], errors="coerce", utc=True)
        )
    values = [row["value"] for row in rows]
    pie_eligible = (
        2 <= len(rows) <= 20
        and all(value >= 0 for value in values)
        and sum(values) > 0
    )
    if is_temporal:
        recommendation = "line"
        reason = "This field contains dates, so a line chart shows the trend in time order."
    elif pie_eligible and len(rows) <= 5:
        recommendation = "pie"
        reason = "This small, non-negative category set is suitable for showing shares."
    else:
        recommendation = "bar"
        reason = "A bar chart makes it easiest to compare values across categories."
    return rows, metric_option["label"], is_temporal, pie_eligible, recommendation, reason


def profile(df: pd.DataFrame) -> dict:
    numeric_columns = list(df.select_dtypes(include="number").columns)
    category_column = next(
        (column for column in df.columns if column not in numeric_columns), None
    )
    numeric_sums = {
        str(column): _json_number(df[column].sum())
        for column in numeric_columns
    }

    units_column = next(
        (
            column
            for column in df.columns
            if re.search(
                r"(^|_)(units?_sold|quantity|qty|volume)($|_)",
                re.sub(r"[^a-z0-9]+", "_", str(column).lower()).strip("_"),
            )
        ),
        None,
    )
    revenue_values, revenue_label, derived_revenue, _ = _revenue_metric(df)

    groups = []
    if category_column is not None:
        labels = df[category_column].astype("string").fillna("Missing")
        grouped = df.groupby(labels, sort=False, dropna=False).groups
        revenue_by_label = {}
        for label, indexes in grouped.items():
            rows = df.loc[indexes]
            row_group = {
                "label": str(label),
                "count": len(rows),
                "sums": {
                    str(column): _json_number(rows[column].sum())
                    for column in numeric_columns
                },
            }
            if revenue_values is not None:
                total = revenue_values.loc[indexes].sum()
                row_group["revenue"] = _json_number(total)
                revenue_by_label[str(label)] = total
            groups.append(row_group)
        rank_key = (
            lambda item: item.get("revenue", 0)
            if revenue_values is not None else item["count"]
        )
        groups.sort(key=rank_key, reverse=True)
        if len(groups) > 10:
            remaining = groups[9:]
            other = {
                "label": "Other categories",
                "count": sum(group["count"] for group in remaining),
                "sums": {
                    str(column): sum(group["sums"][str(column)] for group in remaining)
                    for column in numeric_columns
                },
            }
            if revenue_values is not None:
                other["revenue"] = sum(group["revenue"] for group in remaining)
            groups = groups[:9] + [other]

    revenue = None
    if revenue_values is not None:
        top_category = max(revenue_by_label, key=revenue_by_label.get) if category_column is not None and revenue_by_label else None
        revenue = {
            "label": revenue_label,
            "total": _json_number(revenue_values.sum()),
            "derived": derived_revenue,
            "top_category": top_category,
            "top_category_total": _json_number(revenue_by_label[top_category]) if top_category else None,
        }

    overview = {
        "category_column": str(category_column) if category_column is not None else None,
        "categories": groups,
        "numeric_sums": numeric_sums,
        "revenue": revenue,
        "units": {
            "label": str(units_column),
            "total": numeric_sums.get(str(units_column), 0),
        } if units_column else None,
    }
    return {
        "rows": len(df),
        "columns": [{"name": c, "type": str(t)} for c, t in df.dtypes.items()],
        "missing": int(df.isna().sum().sum()),
        "duplicates": int(df.astype(str).duplicated().sum()),
        "preview": records(df.head(10)),
        "overview": overview,
    }

def _json_number(value):
    value = value.item() if hasattr(value, "item") else value
    if isinstance(value, float) and not pd.notna(value):
        return 0
    return value

def run_sql(df: pd.DataFrame, sql: str) -> pd.DataFrame:
    """Run one SELECT against an isolated in-memory table named data."""
    con = duckdb.connect(config={"memory_limit": "512MB", "threads": 2})
    timer = threading.Timer(5, con.interrupt)
    try:
        con.register("source", df)
        con.execute("CREATE TABLE data AS SELECT * FROM source")
        con.unregister("source")
        con.execute("SET enable_external_access=false")  # no files or network
        con.execute("SET lock_configuration=true")
        statements = con.extract_statements(sql)
        if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
            raise ValueError("Only a single SELECT query is allowed.")
        timer.start()
        cursor = con.execute(statements[0])
        names = [d[0] for d in cursor.description]
        return pd.DataFrame(cursor.fetchmany(200), columns=names)
    finally:
        timer.cancel()
        con.close()
