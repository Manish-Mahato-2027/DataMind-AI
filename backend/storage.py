import os
import uuid
from pathlib import Path

import pandas as pd

import analytics
from database import BACKEND_DIR


DATA_ROOT = Path(os.getenv("DATA_ROOT", str(BACKEND_DIR / "data"))).resolve()


def configure_storage(root: str | Path) -> None:
    global DATA_ROOT
    DATA_ROOT = Path(root).resolve()


def _safe_filename(name: str) -> str:
    return name.replace("\\", "/").rsplit("/", 1)[-1] or "dataset.csv"


def save_upload(user_id: int, name: str, raw: bytes) -> tuple[str, str]:
    filename = _safe_filename(name)
    extension = filename.lower().rsplit(".", 1)[-1]
    directory = DATA_ROOT / "users" / str(user_id) / "datasets"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{uuid.uuid4()}.{extension}"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(raw)
    os.replace(temporary, path)
    return filename, str(path)


def save_cleaned(user_id: int, raw: bytes) -> str:
    directory = DATA_ROOT / "users" / str(user_id) / "datasets"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{uuid.uuid4()}.csv"
    temporary = path.with_suffix(".csv.tmp")
    temporary.write_bytes(raw)
    os.replace(temporary, path)
    return str(path)


def load_frame(path: str) -> pd.DataFrame:
    source = Path(path)
    return analytics.load(source.name, source.read_bytes())


def save_report(user_id: int, report_id: str, extension: str, raw: bytes) -> str:
    directory = DATA_ROOT / "users" / str(user_id) / "reports"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{report_id}.{extension}"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(raw)
    os.replace(temporary, path)
    return str(path)
