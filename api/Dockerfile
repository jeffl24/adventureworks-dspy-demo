# ============================================================================
# adventureworks-dspy-demo API image
#
# Multi-stage build:
#   1. embedding-model: pre-downloads the sentence-transformers model into
#      an HF cache so the runtime container doesn't hit the network on boot.
#   2. builder: uses `uv sync --frozen` to resolve the venv from uv.lock.
#   3. runtime: python:3.12-slim with the venv, the app source, and config.
#
# Build context must be the repo root (docker build -f api/Dockerfile .).
# ============================================================================

# ───────────── model-cache ─────────────
FROM python:3.12-slim AS embedding-model
ARG ENABLE_FACT_SYSTEM=true
ARG ENABLE_KNOWLEDGE_SYSTEM=true
ARG FACT_EMBEDDING_MODEL=ibm-granite/granite-embedding-125m-english
ENV HF_HOME=/opt/hf-cache PYTHONDONTWRITEBYTECODE=1

RUN mkdir -p /opt/hf-cache

RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    if [ "$ENABLE_FACT_SYSTEM" = "true" ] || [ "$ENABLE_KNOWLEDGE_SYSTEM" = "true" ]; then \
        pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
        pip install --no-cache-dir sentence-transformers && \
        echo "Pre-downloading embedding model: $FACT_EMBEDDING_MODEL" && \
        python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('$FACT_EMBEDDING_MODEL'); print('Model downloaded successfully')" ; \
    else \
        echo "Fact+knowledge systems disabled, skipping model download" ; \
    fi

# ───────────── builder (deps) ─────────────
FROM python:3.12-slim AS builder
ARG DEV_MODE=false
ENV PIP_DISABLE_PIP_VERSION_CHECK=on PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 PIP_ROOT_USER_ACTION=ignore

WORKDIR /opt/app
COPY api/pyproject.toml api/uv.lock ./
RUN --mount=type=cache,id=pip-cache,target=/root/.cache/pip,sharing=locked \
    --mount=type=cache,id=uv-cache,target=/root/.cache/uv,sharing=locked \
    pip install --upgrade pip uv \
    && (if [ "$DEV_MODE" = "true" ]; then \
            uv sync --frozen --no-install-project --no-editable ; \
        else \
            uv sync --frozen --no-dev --no-install-project --no-editable ; \
        fi)

# ───────────── runtime ─────────────
FROM python:3.12-slim
RUN useradd -ms /bin/bash worker
WORKDIR /home/worker/api

ENV PATH="/home/worker/api/venv/bin:${PATH}" \
    HF_HOME=/home/worker/api/hf-cache \
    PYTHONPATH=/home/worker/api

# Cached HF embedding model (from the model-cache stage)
COPY --from=embedding-model --chown=worker:worker /opt/hf-cache ./hf-cache

# Venv with app dependencies (from the builder stage)
COPY --from=builder --chown=worker:worker /opt/app/.venv ./venv

# App sources (build context = repo root)
COPY api/ .
COPY config/ ./config/

# Config paths inside the container
ENV AGENT_CONFIG_PATH=config/agent-config.json \
    SQL_AGENT_CONFIG_PATH=config/sql-agent-config.json \
    DB_SEED_FILE_PATH=config/db-seed.json

# Writable dirs for logs and any runtime-generated files
RUN mkdir -p /home/worker/api/logs && chown -R worker:worker /home/worker/api/logs

USER worker

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8000"]
