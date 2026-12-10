"""Интеграционные тесты с реальной PostgreSQL через testcontainers.

Требуют Docker. Запуск: pytest tests/test_integration.py
Если Docker недоступен, тест помечается skip.
"""
import pytest

pytest.importorskip("testcontainers")

from testcontainers.postgres import PostgresContainer  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


def _docker_available():
    try:
        import docker
        docker.from_env().ping()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _docker_available(),
                                reason="Docker недоступен — интеграционные тесты пропущены")


@pytest.fixture(scope="module")
def pg_client():
    with PostgresContainer("postgres:16-alpine") as pg:
        engine = create_engine(pg.get_connection_url())
        Base.metadata.create_all(bind=engine)
        TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

        def override_get_db():
            db = TestingSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        yield TestClient(app)
        app.dependency_overrides.clear()


def test_t1_t2_full_flow_on_postgres(pg_client):
    # Т1 + Т2: репозиторий -> пайплайн -> запуск сохраняются в реальной PostgreSQL
    repo = pg_client.post("/repositories",
                          json={"name": "intg", "vcs_url": "https://git/x"}).json()
    pipe = pg_client.post("/pipelines",
                          json={"name": "p", "repository_id": repo["id"]}).json()
    run = pg_client.post("/runs", json={"pipeline_id": pipe["id"]}).json()
    loaded = pg_client.get(f"/runs/{run['id']}").json()
    assert loaded["id"] == run["id"]
    assert loaded["status"] == "new"


def test_t2_cascade_delete_on_postgres(pg_client):
    # удаление запуска удаляет его развёртывания (ON DELETE через cascade ORM)
    repo = pg_client.post("/repositories",
                          json={"name": "c", "vcs_url": "https://git/c"}).json()
    pipe = pg_client.post("/pipelines",
                          json={"name": "p", "repository_id": repo["id"]}).json()
    run_id = pg_client.post("/runs", json={"pipeline_id": pipe["id"]}).json()["id"]
    pg_client.patch(f"/runs/{run_id}/status", json={"status": "success"})
    dep_id = pg_client.post(f"/runs/{run_id}/deploy",
                            json={"environment": "staging"}).json()["id"]
    assert pg_client.delete(f"/runs/{run_id}").status_code == 204
    assert pg_client.get(f"/deployments/{dep_id}").status_code == 404


def test_t3_deploy_and_rollback_on_postgres(pg_client):
    # Т3: развёртывание и откат фиксируются в PostgreSQL
    repo = pg_client.post("/repositories",
                          json={"name": "d", "vcs_url": "https://git/d"}).json()
    pipe = pg_client.post("/pipelines",
                          json={"name": "p", "repository_id": repo["id"]}).json()
    run_id = pg_client.post("/runs", json={"pipeline_id": pipe["id"]}).json()["id"]
    pg_client.patch(f"/runs/{run_id}/status", json={"status": "success"})
    dep = pg_client.post(f"/runs/{run_id}/deploy",
                         json={"environment": "production", "strategy": "blue_green"}).json()
    assert dep["strategy"] == "blue_green"
    pg_client.post(f"/deployments/{dep['id']}/rollback")
    assert pg_client.get(f"/deployments/{dep['id']}").json()["status"] == "rolled_back"
