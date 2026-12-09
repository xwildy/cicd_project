"""Подключение к БД (SQLAlchemy).

Локально и в тестах используется SQLite, в docker-compose — PostgreSQL
(адрес приходит через переменную окружения DATABASE_URL).
"""
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./cicd.db")

# SQLite по умолчанию запрещает работу с соединением из другого потока,
# а FastAPI обрабатывает запросы в пуле потоков.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    """Зависимость FastAPI: одна сессия БД на один запрос."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
