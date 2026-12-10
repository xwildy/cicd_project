"""Модели данных CI/CD-платформы.

Т1 (пайплайн как код):  Repository -> Pipeline (config = YAML)
Т2 (запуск и статус):   Pipeline -> Run
Т3 (развёртывание):     Run -> Deployment
"""
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from .database import Base


# ---------- Т1. Пайплайн как код ----------
class Repository(Base):
    __tablename__ = "repositories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    vcs_url = Column(String, nullable=False)
    pipelines = relationship("Pipeline", back_populates="repository",
                             cascade="all, delete-orphan")


class Pipeline(Base):
    __tablename__ = "pipelines"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    repository_id = Column(Integer, ForeignKey("repositories.id"), nullable=False, index=True)
    config = Column(Text, nullable=False, default="stages: [build, test, deploy]")
    repository = relationship("Repository", back_populates="pipelines")
    runs = relationship("Run", back_populates="pipeline",
                        cascade="all, delete-orphan")


# ---------- Т2. Запуск и статус ----------
class Run(Base):
    __tablename__ = "runs"

    id = Column(Integer, primary_key=True, index=True)
    pipeline_id = Column(Integer, ForeignKey("pipelines.id"), nullable=False, index=True)
    status = Column(String, default="new")  # new/running/success/failed
    commit_sha = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    pipeline = relationship("Pipeline", back_populates="runs")
    deployments = relationship("Deployment", back_populates="run",
                               cascade="all, delete-orphan")


# ---------- Т3. Развёртывание с откатом ----------
class Deployment(Base):
    __tablename__ = "deployments"

    id = Column(Integer, primary_key=True, index=True)
    run_id = Column(Integer, ForeignKey("runs.id"), nullable=False, index=True)
    environment = Column(String, nullable=False)   # staging / production
    strategy = Column(String, nullable=False)      # rolling / blue_green / canary
    status = Column(String, default="deployed")    # deployed / rolled_back
    created_at = Column(DateTime, server_default=func.now())
    run = relationship("Run", back_populates="deployments")
