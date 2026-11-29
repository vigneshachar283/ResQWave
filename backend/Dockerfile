FROM python:3.12-slim

WORKDIR /app

# system deps for asyncpg + shapely wheels are prebuilt; keep minimal
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml /app/pyproject.toml
COPY backend/app /app/app

# install runtime deps (no test extras in image)
RUN pip install --no-cache-dir \
    "fastapi>=0.110" "uvicorn[standard]>=0.29" "pydantic>=2.6" "pydantic-settings>=2.2" \
    "sqlalchemy[asyncio]>=2.0" "asyncpg>=0.29" "geoalchemy2>=0.14" "alembic>=1.13" \
    "httpx>=0.27" "redis>=5.0" "websockets>=12" "shapely>=2.0" "apscheduler>=3.10"

ENV PYTHONPATH=/app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
