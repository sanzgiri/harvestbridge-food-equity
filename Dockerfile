FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1 \
    PORT=8080

WORKDIR /app

# Install uv for fast deterministic builds
RUN pip install --no-cache-dir uv

COPY pyproject.toml README.md .python-version ./
COPY src ./src
COPY food_equity_agent ./food_equity_agent
COPY scripts ./scripts

RUN uv sync --no-dev --frozen || uv sync --no-dev

# Pre-seed local mirror DB as fallback if BigQuery is not configured
RUN uv run python scripts/seed_local_db.py

EXPOSE 8080

CMD ["sh", "-c", "uv run uvicorn harvestbridge.api:app --host 0.0.0.0 --port ${PORT:-8080}"]
