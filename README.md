# DataMind AI | AI-Powered Data Analytics Workspace

![Python](https://img.shields.io/badge/Python-3776AB?style=flat&logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white) ![React](https://img.shields.io/badge/React-20232A?style=flat&logo=react&logoColor=white) ![Vite](https://img.shields.io/badge/Vite-646CFF?style=flat&logo=vite&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat&logo=postgresql&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat&logo=docker&logoColor=white)

A private workspace for uploading, cleaning, analysing and reporting on tabular data.

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Demo](#demo)
- [Technologies Used](#technologies-used)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Docker Compose](#docker-compose)
- [Deployment](#deployment)
- [Testing and CI](#testing-and-ci)
- [Sections](#sections)
- [Customization Guide](#customization-guide)
- [Future Enhancements](#future-enhancements)
- [Contributing](#contributing)
- [License](#license)
- [Contact](#contact)
- [Acknowledgments](#acknowledgments)

## Overview

DataMind AI brings data profiling, cleaning, plain-English questions, charts, forecasting and reporting into one web app, so you can move from a raw file to a downloadable report in one place.

## Features

- **🔐 Private Accounts**: Email and password sign-in, with each user's data kept separate
- **📂 Data Upload**: CSV, XLSX and JSON, with profiling and versioned cleaning
- **🤖 AI Analyst**: Turns a question into SQL, runs it and explains the result
- **📚 Document Q&A**: Answers from TXT, Markdown and text-based PDF files, with citations
- **📊 Visualizations**: Interactive charts for comparing your data
- **📈 Forecasting**: Linear-trend predictions with error metrics
- **🚨 Anomaly Detection**: Finds unusual rows using Isolation Forest
- **📄 Reports**: Download as PDF, XLSX or CSV

## Demo

Visit the live app: [DataMind AI](https://datamind-ai-ready.onrender.com/)

## Technologies Used

| Layer | Tools |
|---|---|
| Frontend | React 18, Vite 6, Tailwind CSS 4, Plotly, TanStack Table |
| Backend | Python 3.11, FastAPI, SQLAlchemy, Pandas, DuckDB, scikit-learn |
| AI | Groq, LangGraph, ChromaDB |
| Database | SQLite (local), PostgreSQL (Docker and Render) |

## Project Structure

```text
backend/    API, analysis and tests (see backend/README.md)
frontend/   React app (see frontend/README.md)
datasets/   Sample sales.csv
```

## Getting Started

### Prerequisites

- Python 3.11
- Node.js 20 or newer
- A Groq API key (only for AI features)

### Installation

```bash
git clone https://github.com/Manish-Mahato-2027/DataMind-AI.git
cd DataMind-AI
```

Terminal 1 (PowerShell):

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # then edit .env
uvicorn main:app --reload
```

Terminal 2:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173, create an account and upload `datasets/sales.csv`.

## Docker Compose

Create a `.env` file in the project root:

```dotenv
POSTGRES_PASSWORD=use_long_random_letters_and_numbers
JWT_SECRET=use_a_long_random_value
GROQ_API_KEY=
```

```powershell
docker compose up --build
```

Open http://localhost:5173. `GROQ_API_KEY` is only needed for AI features.

## Deployment

`render.yaml` defines a PostgreSQL database, a Docker API with a 1 GB disk at `/data`, and a static frontend. Set `GROQ_API_KEY` in the Render dashboard. The API's `CORS_ORIGINS` must match the frontend address, and the frontend's `VITE_API_BASE_URL` must match the API address.

## Testing and CI

GitHub Actions runs the backend tests and the frontend build on every push and pull request.

## Sections

- **Overview**: Summary of the selected dataset
- **Datasets**: Upload, preview, clean and view versions
- **AI Analyst**: Ask questions about your data
- **Visualizations**: Choose fields and view charts
- **Predictions**: Forecast trends
- **Reports**: Generate and download files
- **Settings**: Account details

## Customization Guide

- **AI model**: set `GROQ_MODEL` in `backend/.env`.
- **Chart colors**: edit `chartPalette` in `frontend/src/main.jsx` and `CHART_PALETTE` in `backend/charts.py`.
- **Upload limits**: edit `backend/main.py` and `backend/analytics.py`, and `client_max_body_size` in `frontend/nginx.conf`.

## Future Enhancements

Ideas for later releases:

- [ ] Delete datasets and reports
- [ ] Password reset
- [ ] More forecasting models
- [ ] OCR for scanned PDFs
- [ ] Frontend tests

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

- **FastAPI**, **React** and **Vite** for the application framework
- **Groq** and **LangGraph** for the AI workflows
- **Plotly** for interactive charts

---

**Made with ❤️ by Manish Kumar Mahato**

### Quick Links

- [View Live App](https://datamind-ai-ready.onrender.com/)
- [Report Issues](https://github.com/Manish-Mahato-2027/DataMind-AI/issues)

**⭐ Star this repo if you found it helpful!**
