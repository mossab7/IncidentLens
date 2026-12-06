FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_SYSTEM_PYTHON=1
WORKDIR /app
RUN pip install --no-cache-dir uv==0.13.0
COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev --no-install-project
COPY backend ./backend
ENV PATH="/app/.venv/bin:$PATH" PYTHONPATH=/app/backend
WORKDIR /app/backend
