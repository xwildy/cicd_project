# CI/CD Platform API — сквозной проект ТРПС (вариант 6)

Мини-аналог Jenkins. Ядро системы — три сквозных требования, выделенные в ЛР №1:

| | Требование ядра | Маршруты |
|---|---|---|
| **Т1** | Пайплайн как код: репозиторий + YAML-конфигурация с проверкой | `/repositories`, `/pipelines`, `/pipelines/{id}/validate` |
| **Т2** | Запуск пайплайна и отслеживание статуса | `/runs`, `/runs/{id}`, `/runs/{id}/status` |
| **Т3** | Развёртывание успешного запуска с откатом | `/runs/{id}/deploy`, `/deployments/{id}`, `/deployments/{id}/rollback` |

Плюс мониторинг (Prometheus + Grafana) и цифровой двойник — прогноз длительности
пайплайна линейной регрессией. Лабораторные работы №3–5 по дисциплине
«Технологии разработки программных средств».

## Структура

```
app/            FastAPI: database.py, models.py, schemas.py, validator.py, main.py
tests/          pytest: 12 модульных (test_api.py) + 3 интеграционных (testcontainers)
ml/             train.py, model.pkl, prediction.png
monitoring/     prometheus.yml, grafana_dashboard.json, provisioning Grafana
Dockerfile, docker-compose.yml, setup.cfg (flake8, mypy), .github/workflows/ci.yml
```

## Запуск локально (macOS / Linux)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python ml/train.py            # test: R2=0.962 MAE=11.7 RMSE=14.7
flake8 app tests ml && mypy app
pytest -v --cov=app           # 12 passed (+3 интеграционных, если запущен Docker)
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

## CI/CD (GitHub Actions) — 3 этапа

1. **Lint** — flake8 + mypy.
2. **Test** — pytest с покрытием (порог 80 %).
3. **Build & Push** — Docker-образ в GHCR (только из `main`), кэш слоёв.

## Эндпоинты (12 маршрутов ядра + служебные)

| Т | Метод | Путь | Назначение |
|---|---|---|---|
| Т1 | POST / GET | /repositories | создать / список репозиториев |
| Т1 | POST | /pipelines | создать пайплайн (404 без репозитория, 422 при ошибке YAML) |
| Т1 | GET | /pipelines | список пайплайнов |
| Т1 | POST | /pipelines/{id}/validate | проверить конфигурацию |
| Т2 | POST | /runs | создать запуск (404 без пайплайна) |
| Т2 | GET | /runs/{id} | получить запуск |
| Т2 | PATCH | /runs/{id}/status | сменить статус (422 при недопустимом) |
| Т2 | DELETE | /runs/{id} | удалить запуск |
| Т3 | POST | /runs/{id}/deploy | развернуть (409, если запуск не success) |
| Т3 | GET | /deployments/{id} | получить развёртывание |
| Т3 | POST | /deployments/{id}/rollback | откатить (409 при повторном откате) |
| — | GET | /health, /metrics | живость, метрики Prometheus |
| — | POST / GET | /predict, /predict/chart | прогноз длительности, график «прогноз vs факт» |

Пример запроса прогноза:

```json
{"stages": 5, "jobs": 12, "kloc": 8, "cache_hit": 0.6, "tests": 200, "runner": 0, "strategy": 0}
```
→ `{"predicted_seconds": 234.1}`
