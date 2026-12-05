FROM node:24-bookworm-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
ENV TOOLPILOT_DATA_DIR=/data TOOLPILOT_FRONTEND_DIR=/app/frontend/dist
COPY pyproject.toml uv.lock ./
COPY backend/ ./backend/
COPY alembic.ini ./
RUN uv sync --locked --no-dev --no-editable
COPY --from=frontend /app/frontend/dist ./frontend/dist
COPY experiments/ ./experiments/
COPY evaluation/ ./evaluation/
RUN useradd --system --uid 10001 --user-group toolpilot \
    && install -d -o toolpilot -g toolpilot /data
USER toolpilot
ENV PATH="/app/.venv/bin:${PATH}"
EXPOSE 8000
CMD ["uvicorn", "toolpilot.api:app", "--host", "0.0.0.0", "--port", "8000"]
