"""Модульные тесты API CI/CD-платформы: успех, ошибки, границы."""


def _make_pipeline(client):
    repo = client.post("/repositories",
                       json={"name": "demo", "vcs_url": "https://github.com/x/y"}).json()
    pipe = client.post("/pipelines",
                       json={"name": "build", "repository_id": repo["id"]}).json()
    return pipe["id"]


# --- успешные сценарии ---
def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_create_repository(client):
    r = client.post("/repositories",
                    json={"name": "repo", "vcs_url": "https://git/x"})
    assert r.status_code == 201
    assert r.json()["id"] > 0


def test_create_and_get_run(client):
    pid = _make_pipeline(client)
    run = client.post("/runs", json={"pipeline_id": pid, "commit_sha": "abc"})
    assert run.status_code == 201
    rid = run.json()["id"]
    assert client.get(f"/runs/{rid}").json()["status"] == "new"


def test_update_run_status(client):
    pid = _make_pipeline(client)
    rid = client.post("/runs", json={"pipeline_id": pid}).json()["id"]
    resp = client.patch(f"/runs/{rid}/status", json={"status": "success"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "success"


# --- ошибочные сценарии ---
def test_run_for_missing_pipeline(client):
    assert client.post("/runs", json={"pipeline_id": 999}).status_code == 404


def test_get_missing_run(client):
    assert client.get("/runs/12345").status_code == 404


def test_pipeline_for_missing_repository(client):
    assert client.post("/pipelines",
                       json={"name": "p", "repository_id": 999}).status_code == 404


# --- граничные случаи ---
def test_invalid_status_rejected(client):
    pid = _make_pipeline(client)
    rid = client.post("/runs", json={"pipeline_id": pid}).json()["id"]
    assert client.patch(f"/runs/{rid}/status",
                        json={"status": "BAD"}).status_code == 422


def test_empty_repository_name_rejected(client):
    assert client.post("/repositories",
                       json={"name": "", "vcs_url": "https://git/x"}).status_code == 422


def test_metrics_endpoint(client):
    client.get("/health")
    body = client.get("/metrics").text
    assert "app_requests_total" in body
