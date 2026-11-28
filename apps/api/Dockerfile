FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH" \
    UPLOAD_DIR=/app/uploads \
    FASTEMBED_CACHE_PATH=/app/.fastembed_cache

WORKDIR /app

RUN pip install --no-cache-dir uv==0.9.5

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app

RUN uv sync --frozen --no-dev \
    && mkdir -p /app/uploads /app/.fastembed_cache

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
