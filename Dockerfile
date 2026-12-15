FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --system cloudops && \
    useradd --system --gid cloudops --create-home cloudops

COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY migrations/ ./migrations/
COPY alembic.ini ./

RUN pip install --no-cache-dir .

USER cloudops

EXPOSE 8000

CMD ["uvicorn", "cloudops.main:app", "--host", "0.0.0.0", "--port", "8000"]
