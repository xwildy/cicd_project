"""Модели данных CI/CD-платформы: Repository -> Pipeline -> Run."""
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import relationship

from .database import Base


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
    repository_id = Column(Integer, ForeignKey("repositories.id"), nullable=False)
    repository = relationship("Repository", back_populates="pipelines")
    runs = relationship("Run", back_populates="pipeline",
                        cascade="all, delete-orphan")


class Run(Base):
    __tablename__ = "runs"

    id = Column(Integer, primary_key=True, index=True)
    pipeline_id = Column(Integer, ForeignKey("pipelines.id"), nullable=False)
    status = Column(String, default="new")  # new/running/success/failed
    commit_sha = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    pipeline = relationship("Pipeline", back_populates="runs")
