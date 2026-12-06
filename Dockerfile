FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app/src:/app

COPY --from=ghcr.io/astral-sh/uv:0.10.9 /uv /bin/uv

# Azure CLI in its own venv so it can't clash with app dependencies
RUN uv venv /opt/az && uv pip install --prerelease=allow --python /opt/az/bin/python azure-cli==2.94.0 \
    && printf '#!/bin/sh\nexec /opt/az/bin/python -m azure.cli "$@"\n' > /usr/local/bin/az \
    && chmod +x /usr/local/bin/az

RUN uv venv /opt/venv
WORKDIR /app
COPY requirements.txt .
RUN uv pip install -r requirements.txt

ARG UID=1000
ARG GID=1000
RUN groupadd -g ${GID} app && useradd -m -u ${UID} -g ${GID} app
COPY --chown=app:app . .
USER app
