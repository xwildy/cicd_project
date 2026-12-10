"""Модульные тесты API по требованиям ядра Т1–Т3.

Группы: успешные сценарии, ошибочные сценарии (404/409), граничные случаи (422).
"""
BAD_YAML = "stages: [build, test"          # синтаксическая ошибка YAML
UNKNOWN_STAGE = "stages: [build, teleport]"  # этапа teleport нет


def _make_repo(client):
    return client.post("/repositories",
                       json={"name": "demo", "vcs_url": "https://github.com/x/y"}).json()["id"]


def _make_pipeline(client, config="stages: [build, test, deploy]"):
    rid = _make_repo(client)
    return client.post("/pipelines",
                       json={"name": "build", "repository_id": rid, "config": config})


def _make_run(client, status=None):
    pid = _make_pipeline(client).json()["id"]
    run_id = client.post("/runs", json={"pipeline_id": pid, "commit_sha": "abc"}).json()["id"]
    if status:
        client.patch(f"/runs/{run_id}/status", json={"status": status})
    return run_id


# ---------- Т1. Пайплайн как код ----------
def test_t1_create_pipeline_with_valid_config(client):
    resp = _make_pipeline(client)
    assert resp.status_code == 201
    assert resp.json()["config"].startswith("stages")


def test_t1_validate_saved_config(client):
    pid = _make_pipeline(client).json()["id"]
    result = client.post(f"/pipelines/{pid}/validate").json()
    assert result == {"valid": True, "stages": ["build", "test", "deploy"], "errors": []}


def test_t1_invalid_config_rejected(client):
    assert _make_pipeline(client, BAD_YAML).status_code == 422
    assert _make_pipeline(client, UNKNOWN_STAGE).status_code == 422


def test_t1_pipeline_for_missing_repository(client):
    resp = client.post("/pipelines", json={"name": "p", "repository_id": 999})
    assert resp.status_code == 404


# ---------- Т2. Запуск и статус ----------
def test_t2_create_and_get_run(client):
    run_id = _make_run(client)
    assert client.get(f"/runs/{run_id}").json()["status"] == "new"


def test_t2_update_run_status(client):
    run_id = _make_run(client)
    resp = client.patch(f"/runs/{run_id}/status", json={"status": "success"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "success"


def test_t2_run_for_missing_pipeline(client):
    assert client.post("/runs", json={"pipeline_id": 999}).status_code == 404
    assert client.get("/runs/12345").status_code == 404


def test_t2_invalid_status_rejected(client):
    run_id = _make_run(client)
    assert client.patch(f"/runs/{run_id}/status", json={"status": "BAD"}).status_code == 422


# ---------- Т3. Развёртывание с откатом ----------
def test_t3_deploy_and_rollback(client):
    run_id = _make_run(client, status="success")
    dep = client.post(f"/runs/{run_id}/deploy",
                      json={"environment": "staging", "strategy": "canary"})
    assert dep.status_code == 201
    dep_id = dep.json()["id"]
    back = client.post(f"/deployments/{dep_id}/rollback")
    assert back.json()["status"] == "rolled_back"


def test_t3_deploy_unfinished_run_conflict(client):
    run_id = _make_run(client)                       # статус new, не success
    resp = client.post(f"/runs/{run_id}/deploy", json={"environment": "production"})
    assert resp.status_code == 409


def test_t3_double_rollback_and_bad_environment(client):
    run_id = _make_run(client, status="success")
    assert client.post(f"/runs/{run_id}/deploy",
                       json={"environment": "moon"}).status_code == 422
    dep_id = client.post(f"/runs/{run_id}/deploy",
                         json={"environment": "production"}).json()["id"]
    client.post(f"/deployments/{dep_id}/rollback")
    assert client.post(f"/deployments/{dep_id}/rollback").status_code == 409


# ---------- служебные маршруты ----------
def test_health_metrics_and_predict(client):
    assert client.get("/health").json() == {"status": "ok"}
    client.get("/runs/12345")
    body = client.get("/metrics").text
    assert "app_requests_total" in body
    assert 'endpoint="/runs/{run_id}"' in body          # шаблон, а не /runs/12345
    resp = client.post("/predict", json={"stages": 5, "jobs": 12, "kloc": 8,
                                         "cache_hit": 0.6, "tests": 200})
    assert resp.status_code == 200
    assert resp.json()["predicted_seconds"] > 0
    assert client.post("/predict", json={"stages": 0, "jobs": 1, "kloc": 1,
                                         "cache_hit": 0.5, "tests": 1}).status_code == 422
