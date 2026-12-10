"""FastAPI-приложение CI/CD-платформы.

Ядро системы — три сквозных требования:
  Т1 — пайплайн как код: репозиторий, пайплайн, проверка YAML-конфигурации;
  Т2 — запуск пайплайна и отслеживание статуса;
  Т3 — развёртывание успешного запуска и откат.
Плюс служебные маршруты: /health, /metrics (ЛР4) и /predict (ЛР5).
"""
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
from .validator import validate_config

Base.metadata.create_all(bind=engine)

app = FastAPI(title="CI/CD Platform API", version="2.0.0")

# --- метрики Prometheus (ЛР4) ---
REQUESTS = Counter("app_requests_total", "Всего запросов", ["method", "endpoint", "status"])
LATENCY = Histogram("app_request_latency_seconds", "Время обработки запроса", ["endpoint"])
VALIDATIONS = Counter("app_config_validations_total", "Проверки конфигурации (Т1)", ["result"])
RUNS_CREATED = Counter("app_runs_created_total", "Создано запусков пайплайнов (Т2)")
DEPLOYMENTS = Counter("app_deployments_total", "Развёртывания и откаты (Т3)", ["action"])


@app.middleware("http")
async def metrics_middleware(request, call_next):
    start = time.time()
    response = await call_next(request)
    # шаблон маршрута (/runs/{run_id}), а не сырой путь (/runs/17):
    # иначе каждая запись порождает новую серию метрик (рост кардинальности)
    route = request.scope.get("route")
    endpoint = getattr(route, "path", request.url.path)
    LATENCY.labels(endpoint).observe(time.time() - start)
    REQUESTS.labels(request.method, endpoint, response.status_code).inc()
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def _get_or_404(db: Session, model, obj_id: int, name: str):
    obj = db.get(model, obj_id)
    if obj is None:
        raise HTTPException(404, f"{name} not found")
    return obj


# ================= Т1. Пайплайн как код =================
@app.post("/repositories", response_model=schemas.RepositoryOut, status_code=201)
def create_repository(data: schemas.RepositoryCreate, db: Session = Depends(get_db)):
    repo = models.Repository(**data.model_dump())
    db.add(repo)
    db.commit()
    db.refresh(repo)
    return repo


@app.get("/repositories", response_model=list[schemas.RepositoryOut])
def list_repositories(db: Session = Depends(get_db)):
    return db.query(models.Repository).all()


@app.post("/pipelines", response_model=schemas.PipelineOut, status_code=201)
def create_pipeline(data: schemas.PipelineCreate, db: Session = Depends(get_db)):
    _get_or_404(db, models.Repository, data.repository_id, "Repository")
    result = validate_config(data.config)
    VALIDATIONS.labels("ok" if result["valid"] else "error").inc()
    if not result["valid"]:
        raise HTTPException(422, {"errors": result["errors"]})
    pipe = models.Pipeline(**data.model_dump())
    db.add(pipe)
    db.commit()
    db.refresh(pipe)
    return pipe


@app.get("/pipelines", response_model=list[schemas.PipelineOut])
def list_pipelines(db: Session = Depends(get_db)):
    return db.query(models.Pipeline).all()


@app.post("/pipelines/{pipeline_id}/validate", response_model=schemas.ValidationResult)
def validate_pipeline(pipeline_id: int, db: Session = Depends(get_db)):
    pipe = _get_or_404(db, models.Pipeline, pipeline_id, "Pipeline")
    result = validate_config(pipe.config)
    VALIDATIONS.labels("ok" if result["valid"] else "error").inc()
    return result


# ================= Т2. Запуск и статус =================
@app.post("/runs", response_model=schemas.RunOut, status_code=201)
def create_run(data: schemas.RunCreate, db: Session = Depends(get_db)):
    _get_or_404(db, models.Pipeline, data.pipeline_id, "Pipeline")
    run = models.Run(pipeline_id=data.pipeline_id, commit_sha=data.commit_sha, status="new")
    db.add(run)
    db.commit()
    db.refresh(run)
    RUNS_CREATED.inc()
    return run


@app.get("/runs/{run_id}", response_model=schemas.RunOut)
def get_run(run_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, models.Run, run_id, "Run")


@app.patch("/runs/{run_id}/status", response_model=schemas.RunOut)
def update_run_status(run_id: int, data: schemas.RunStatusUpdate, db: Session = Depends(get_db)):
    run = _get_or_404(db, models.Run, run_id, "Run")
    run.status = data.status
    db.commit()
    db.refresh(run)
    return run


@app.delete("/runs/{run_id}", status_code=204)
def delete_run(run_id: int, db: Session = Depends(get_db)):
    run = _get_or_404(db, models.Run, run_id, "Run")
    db.delete(run)
    db.commit()


# ================= Т3. Развёртывание с откатом =================
@app.post("/runs/{run_id}/deploy", response_model=schemas.DeploymentOut, status_code=201)
def deploy_run(run_id: int, data: schemas.DeployRequest, db: Session = Depends(get_db)):
    run = _get_or_404(db, models.Run, run_id, "Run")
    if run.status != "success":
        raise HTTPException(409, "Развернуть можно только успешный запуск")
    dep = models.Deployment(run_id=run.id, environment=data.environment,
                            strategy=data.strategy, status="deployed")
    db.add(dep)
    db.commit()
    db.refresh(dep)
    DEPLOYMENTS.labels("deploy").inc()
    return dep


@app.get("/deployments/{deployment_id}", response_model=schemas.DeploymentOut)
def get_deployment(deployment_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, models.Deployment, deployment_id, "Deployment")


@app.post("/deployments/{deployment_id}/rollback", response_model=schemas.DeploymentOut)
def rollback_deployment(deployment_id: int, db: Session = Depends(get_db)):
    dep = _get_or_404(db, models.Deployment, deployment_id, "Deployment")
    if dep.status == "rolled_back":
        raise HTTPException(409, "Развёртывание уже откатено")
    dep.status = "rolled_back"
    db.commit()
    db.refresh(dep)
    DEPLOYMENTS.labels("rollback").inc()
    return dep


# ================= ЛР5: цифровой двойник =================
ML_DIR = Path(__file__).resolve().parent.parent / "ml"
MODEL_PATH = ML_DIR / "model.pkl"
FEATURES = ["stages", "jobs", "kloc", "cache_hit", "tests", "runner", "strategy"]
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
    features = pd.DataFrame([data.model_dump()])[FEATURES]
    seconds = float(model.predict(features)[0])
    return {"predicted_seconds": round(max(seconds, 0.0), 1)}


@app.get("/predict/chart")
def predict_chart():
    """Визуализация: график «прогноз vs факт» на тестовой выборке."""
    chart = ML_DIR / "prediction.png"
    if not chart.exists():
        raise HTTPException(404, "График не построен (запустите ml/train.py)")
    return FileResponse(chart, media_type="image/png")
