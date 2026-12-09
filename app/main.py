"""FastAPI-приложение CI/CD-платформы: CRUD, метрики, healthcheck, прогноз."""
import time
from pathlib import Path

import joblib
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy.orm import Session
from starlette.responses import Response

from . import models, schemas
from .database import Base, engine, get_db

Base.metadata.create_all(bind=engine)

app = FastAPI(title="CI/CD Platform API", version="1.0.0")

# --- метрики Prometheus (ЛР4) ---
REQUESTS = Counter("app_requests_total", "Всего запросов", ["method", "endpoint", "status"])
LATENCY = Histogram("app_request_latency_seconds", "Время обработки запроса", ["endpoint"])
RUNS_CREATED = Counter("app_runs_created_total", "Создано запусков пайплайнов")


@app.middleware("http")
async def metrics_middleware(request, call_next):
    start = time.time()
    response = await call_next(request)
    LATENCY.labels(request.url.path).observe(time.time() - start)
    REQUESTS.labels(request.method, request.url.path, response.status_code).inc()
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


# ---------- Repositories ----------
@app.post("/repositories", response_model=schemas.RepositoryOut, status_code=201)
def create_repository(data: schemas.RepositoryCreate, db: Session = Depends(get_db)):
    repo = models.Repository(**data.model_dump())
    db.add(repo); db.commit(); db.refresh(repo)
    return repo


@app.get("/repositories", response_model=list[schemas.RepositoryOut])
def list_repositories(db: Session = Depends(get_db)):
    return db.query(models.Repository).all()


# ---------- Pipelines ----------
@app.post("/pipelines", response_model=schemas.PipelineOut, status_code=201)
def create_pipeline(data: schemas.PipelineCreate, db: Session = Depends(get_db)):
    if not db.get(models.Repository, data.repository_id):
        raise HTTPException(404, "Repository not found")
    pipe = models.Pipeline(**data.model_dump())
    db.add(pipe); db.commit(); db.refresh(pipe)
    return pipe


@app.get("/pipelines", response_model=list[schemas.PipelineOut])
def list_pipelines(db: Session = Depends(get_db)):
    return db.query(models.Pipeline).all()


# ---------- Runs ----------
@app.post("/runs", response_model=schemas.RunOut, status_code=201)
def create_run(data: schemas.RunCreate, db: Session = Depends(get_db)):
    if not db.get(models.Pipeline, data.pipeline_id):
        raise HTTPException(404, "Pipeline not found")
    run = models.Run(pipeline_id=data.pipeline_id, commit_sha=data.commit_sha, status="new")
    db.add(run); db.commit(); db.refresh(run)
    RUNS_CREATED.inc()
    return run


@app.get("/runs/{run_id}", response_model=schemas.RunOut)
def get_run(run_id: int, db: Session = Depends(get_db)):
    run = db.get(models.Run, run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


@app.patch("/runs/{run_id}/status", response_model=schemas.RunOut)
def update_run_status(run_id: int, data: schemas.RunStatusUpdate, db: Session = Depends(get_db)):
    run = db.get(models.Run, run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    run.status = data.status
    db.commit(); db.refresh(run)
    return run


@app.delete("/runs/{run_id}", status_code=204)
def delete_run(run_id: int, db: Session = Depends(get_db)):
    run = db.get(models.Run, run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    db.delete(run); db.commit()


# ---------- ЛР5: цифровой двойник (прогноз длительности пайплайна) ----------
ML_DIR = Path(__file__).resolve().parent.parent / "ml"
MODEL_PATH = ML_DIR / "model.pkl"
_model = None


def _get_model():
    """Ленивая загрузка модели: читаем model.pkl один раз при первом запросе."""
    global _model
    if _model is None and MODEL_PATH.exists():
        _model = joblib.load(MODEL_PATH)
    return _model


@app.post("/predict", response_model=schemas.PredictResponse)
def predict(data: schemas.PredictRequest):
    model = _get_model()
    if model is None:
        raise HTTPException(503, "Модель не обучена (запустите ml/train.py)")
    features = pd.DataFrame([{
        "stages": data.stages, "jobs": data.jobs, "kloc": data.kloc,
        "cache_hit": data.cache_hit, "tests": data.tests, "runner": data.runner,
    }])
    seconds = float(model.predict(features)[0])
    return {"predicted_seconds": round(max(seconds, 0.0), 1)}


@app.get("/predict/chart")
def predict_chart():
    """Визуализация: график «прогноз vs факт» на тестовой выборке."""
    chart = ML_DIR / "prediction.png"
    if not chart.exists():
        raise HTTPException(404, "График не построен (запустите ml/train.py)")
    return FileResponse(chart, media_type="image/png")
