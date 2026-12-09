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
    with PostgresContainer("postgres:16-alpine", driver="psycopg2") as pg:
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


def test_db_connection(pg_client):
    # подключение к реальной БД: health + пустой список
    assert pg_client.get("/health").status_code == 200
    assert pg_client.get("/repositories").json() == []


def test_save_and_load(pg_client):
    # сохранение и загрузка данных из PostgreSQL
    repo = pg_client.post("/repositories",
                          json={"name": "intg", "vcs_url": "https://git/x"}).json()
    pipe = pg_client.post("/pipelines",
                          json={"name": "p", "repository_id": repo["id"]}).json()
    run = pg_client.post("/runs", json={"pipeline_id": pipe["id"]}).json()
    loaded = pg_client.get(f"/runs/{run['id']}").json()
    assert loaded["id"] == run["id"]
    assert loaded["status"] == "new"
