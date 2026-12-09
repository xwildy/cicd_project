# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 1) зависимости кэшируются отдельным слоем
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2) исходный код и модель (ЛР5)
COPY app ./app
COPY ml ./ml

EXPOSE 8000

# healthcheck для оркестратора
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status==200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
