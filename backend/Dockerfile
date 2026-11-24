FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
# UV_NO_CACHE: keep uv's download cache (~1.4 GB with torch) out of the image layers
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv UV_NO_CACHE=1 \
    PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev
# DuckDB httpfs (gold build reads silver from MinIO): fetched at build time so runs stay offline
RUN python -c "import duckdb; duckdb.connect().install_extension('httpfs')"

EXPOSE 8000
CMD ["uvicorn", "delve.main:app", "--host", "0.0.0.0", "--port", "8000"]
