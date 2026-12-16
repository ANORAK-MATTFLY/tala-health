# The server and the worker of a shared hospital server (compose.yaml). It contains the model: see docs/licences.md.
# The layout is the repository's, where tala.shared.config expects its files. Build: make shared-server
FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.10.4 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PATH=/app/backend/.venv/bin:$PATH
WORKDIR /app/backend

COPY third_party/Mammo-FM /app/third_party/Mammo-FM
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-cache --no-default-groups --group queue --no-install-project

COPY packaging/NOTICE.txt /app/licences/
COPY third_party/Mammo-CLIP /app/third_party/Mammo-CLIP
COPY artifacts /app/artifacts
COPY backend ./
RUN uv sync --frozen --no-cache --no-default-groups --group queue

RUN useradd --system tala && install --directory --owner tala /data
USER tala
