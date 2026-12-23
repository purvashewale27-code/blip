"""FastAPI backend: serves the pipeline's result files, one live model check, and the website.

Run from the project folder:  .venv\\Scripts\\python -m uvicorn backend.main:app --port 8000
"""
import sys
from pathlib import Path
from typing import Literal

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from features import describe_query  # noqa: E402
from s4_ml import rule_score  # noqa: E402

app = FastAPI(title="BLIP: Security Log Analytics (SIEM-lite)")
saved = joblib.load(ROOT / "models" / "random_forest_dns.joblib")
saved["model"].n_jobs = 1   # one row at a time does not need all CPU cores


@app.get("/api/results/{name}")
def results(name: Literal["ingest", "incidents", "statistics", "ml", "ism"]):
    path = ROOT / "results" / f"{name}.json"
    if not path.exists():
        raise HTTPException(503, "Run the pipeline first: python run_pipeline.py")
    return FileResponse(path, media_type="application/json")


class Query(BaseModel):
    name: str = Field(min_length=1, max_length=253)     # 253 = longest valid DNS name
    queries_60s: int = Field(1, ge=1, le=10_000)


@app.post("/api/classify")
def classify(query: Query):
    """Score one DNS query with the trained Random Forest and with the simple rule."""
    row = describe_query(query.name.strip() or "-", "A", query.queries_60s, query.queries_60s)
    frame = pd.DataFrame([row])
    probability = float(saved["model"].predict_proba(frame[saved["features"]])[0, 1])
    return {"features": row, "probability": probability, "limit": saved["threshold"],
            "model_alert": probability > saved["threshold"], "rule_alert": bool(rule_score(frame)[0] > 1)}


app.mount("/", StaticFiles(directory=ROOT / "website", html=True), name="website")
