# CI/CD Platform API — сквозной проект ТРПС (вариант 6)

Мини-аналог Jenkins: REST API для репозиториев, пайплайнов и запусков,
мониторинг (Prometheus + Grafana) и цифровой двойник — прогноз длительности
пайплайна (линейная регрессия). Лабораторные работы №3–5 по дисциплине
«Технологии разработки программных средств».

## Структура

```
app/            FastAPI: database.py, models.py, schemas.py, main.py
tests/          pytest: 10 модульных (test_api.py) + 2 интеграционных (testcontainers)
ml/             train.py, model.pkl, prediction.png, dataset.csv
monitoring/     prometheus.yml, grafana_dashboard.json, provisioning Grafana
Dockerfile, docker-compose.yml, .github/workflows/ci.yml
```

## Запуск локально (macOS / Linux)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python ml/train.py            # R2=0.956 MAE=12.0, сохраняет модель и график
pytest -v                     # 10 passed (+2 интеграционных, если запущен Docker)
uvicorn app.main:app --reload # http://localhost:8000/docs
```

## Запуск всего стека в Docker

```bash
docker compose up --build
```

| Сервис     | Адрес                         |
|------------|-------------------------------|
| API/Swagger| http://localhost:8000/docs    |
| Метрики    | http://localhost:8000/metrics |
| Prometheus | http://localhost:9090 (Status → Targets) |
| Grafana    | http://localhost:3000 (admin / admin), дашборд «CI/CD Platform API» подключается автоматически |
| Прогноз    | POST /predict, график — GET /predict/chart |

Пример запроса прогноза:

```json
{"stages": 5, "jobs": 12, "kloc": 8, "cache_hit": 0.3, "tests": 120, "runner": 0}
```
→ `{"predicted_seconds": 232.0}`

## Эндпоинты

| Метод | Путь | Назначение |
|---|---|---|
| GET | /health | проверка живости |
| GET | /metrics | метрики Prometheus |
| POST/GET | /repositories | создать / список репозиториев |
| POST/GET | /pipelines | создать (404 без репозитория) / список |
| POST | /runs | создать запуск (404 без пайплайна) |
| GET | /runs/{id} | получить запуск |
| PATCH | /runs/{id}/status | сменить статус (422 при недопустимом) |
| DELETE | /runs/{id} | удалить запуск |
| POST | /predict | прогноз длительности пайплайна (503, если модель не обучена) |
| GET | /predict/chart | график «прогноз vs факт» |
