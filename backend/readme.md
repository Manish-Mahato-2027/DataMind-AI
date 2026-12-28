# DataMind AI | Backend API

![Python](https://img.shields.io/badge/Python-3776AB?style=flat&logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat&logo=postgresql&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat&logo=docker&logoColor=white)

The API for the DataMind AI analytics workspace.

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Demo](#demo)
- [Technologies Used](#technologies-used)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Configuration](#configuration)
- [API Endpoints](#api-endpoints)
- [Customization Guide](#customization-guide)
- [Performance Optimization](#performance-optimization)
- [Limits](#limits)
- [Testing](#testing)
- [Future Enhancements](#future-enhancements)
- [Contributing](#contributing)
- [License](#license)
- [Contact](#contact)
- [Acknowledgments](#acknowledgments)

## Overview

This is the FastAPI service behind DataMind AI. It handles accounts, datasets, AI analysis, documents, forecasting and reports.

## Features

- **🔐 Secure Sign-in**: Argon2 password hashing and JWT access tokens
- **📂 Dataset Versions**: Cleaning creates a new version and keeps the original
- **🤖 AI Workflows**: LangGraph pipelines for data questions and documents
- **🛡️ Safe Queries**: A single `SELECT` in an isolated DuckDB table
- **📈 Analysis**: Forecasting and anomaly detection with scikit-learn
- **📄 Reports**: PDF, XLSX and CSV

## Demo

The deployed app is at [datamind-ai-ready.onrender.com](https://datamind-ai-ready.onrender.com/). Locally, try the endpoints at http://127.0.0.1:8000/docs.

## Technologies Used

- **Web**: FastAPI, Uvicorn, Pydantic
- **Data**: SQLAlchemy, Pandas, DuckDB, scikit-learn
- **AI**: Groq, LangGraph, ChromaDB
- **Output**: ReportLab, openpyxl, Matplotlib, Seaborn

## Project Structure

| File | Role |
|---|---|
| `main.py` | Routes, validation, chat and report flows |
| `auth.py` | Argon2 password hashing and JWT |
| `database.py`, `models.py` | SQLAlchemy setup and tables |
| `storage.py` | Files under `DATA_ROOT` |
| `analytics.py` | Loading, profiling, chart data, safe SQL |
| `advanced.py` | Forecasts, anomalies, document text |
| `charts.py` | PNG charts |
| `workflows.py` | LangGraph chat and document flows |
| `vector_store.py` | ChromaDB, with TF-IDF fallback when it can't be imported |

The `Dockerfile` copies Python files by name, so add any new module to it.

## Getting Started

### Prerequisites

- Python 3.11
- A Groq API key (only for AI features)

### Installation (PowerShell, from `backend/`)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn main:app --reload
```

API: http://127.0.0.1:8000, interactive docs: http://127.0.0.1:8000/docs

## Configuration

| Variable | Purpose | Default |
|---|---|---|
| `APP_ENV` | `development` or `production` | `development` |
| `JWT_SECRET` | Signs login tokens | Development fallback; required in production |
| `DATABASE_URL` | Database connection | SQLite file `datamind.db` |
| `DATA_ROOT` | Uploads, reports and ChromaDB | `backend/data` |
| `GROQ_API_KEY` | Enables AI features | None |
| `GROQ_MODEL` | Model name | `openai/gpt-oss-120b` |
| `CORS_ORIGINS` | Allowed frontend origins, comma-separated | Local Vite addresses |

## API Endpoints

All need `Authorization: Bearer <token>` except health, register and login. Tokens last 45 minutes.

| Method | Route |
|---|---|
| GET | `/api/health` |
| POST | `/api/auth/register`, `/api/auth/login` |
| GET | `/api/auth/me` |
| GET, POST | `/api/datasets` |
| GET | `/api/datasets/latest`, `/api/datasets/{id}/preview`, `/api/datasets/{id}/versions` |
| POST | `/api/datasets/{id}/clean`, `/api/datasets/{id}/visualization` |
| POST | `/api/analysis/eda`, `/api/chat`, `/api/predictions`, `/api/anomalies`, `/api/charts` |
| GET | `/api/history` |
| POST | `/api/documents/{dataset_id}`, `/api/rag` |
| GET, POST | `/api/reports` |
| GET | `/api/reports/{id}/download` |

## Customization Guide

- **New endpoint**: add the route in `main.py` and use `auth.get_current_user` to protect it.
- **New module**: add it to the `COPY` lines in the `Dockerfile`.
- **Different model**: set `GROQ_MODEL`.

## Performance Optimization

- Loaded datasets are cached in memory.
- AI SQL is limited to 5 seconds, 512 MB and 200 rows.

## Limits

- Datasets: 10 MB, 200,000 rows, 100 columns
- Documents: 10 MB and 500,000 extracted characters
- AI SQL: one `SELECT`, 5-second timeout, 200 rows
- Forecast: at least 6 unique dated values, horizon 1–90
- Anomalies: at least 20 complete numeric rows

## Testing

```powershell
pip install pytest
pytest -q
```

## Future Enhancements

- [ ] Delete datasets and reports
- [ ] Password reset
- [ ] OCR for scanned PDFs

## Contributing

1. **Fork the repository**
2. **Create a branch**: `git checkout -b feature/YourFeature`
3. **Commit your changes**: `git commit -m "Add YourFeature"`
4. **Push**: `git push origin feature/YourFeature`
5. **Open a Pull Request**

## License

No license has been added yet.

## Contact

**Manish Kumar Mahato**

- **Email**: [manishmahato2027@gmail.com](mailto:manishmahato2027@gmail.com)
- **LinkedIn**: [Manish Mahato](https://www.linkedin.com/in/manish-mahato-6bb07029a/)
- **GitHub**: [Manish-Mahato-2027](https://github.com/Manish-Mahato-2027)

## Acknowledgments

- **FastAPI**, **Pandas**, **DuckDB** and **scikit-learn**
- **Groq** and **LangGraph**

---

**Made with ❤️ by Manish Kumar Mahato**

### Quick Links

- [View Live App](https://datamind-ai-ready.onrender.com/)
- [Report Issues](https://github.com/Manish-Mahato-2027/DataMind-AI/issues)

**⭐ Star this repo if you found it helpful!**
