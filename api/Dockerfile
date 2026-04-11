# ───────────── model-cache ─────────────
FROM python:3.13-slim AS embedding-model
ARG ENABLE_FACT_SYSTEM=true
ARG FACT_EMBEDDING_MODEL=ibm-granite/granite-embedding-125m-english
ENV HF_HOME=/opt/hf-cache PYTHONDONTWRITEBYTECODE=1

# Ensure the cache directory exists
RUN mkdir -p /opt/hf-cache

RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    if [ "$ENABLE_FACT_SYSTEM" = "true" ]; then \
    pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir sentence-transformers && \
    echo "Pre-downloading embedding model: $FACT_EMBEDDING_MODEL" && \
    python -c "from sentence_transformers import SentenceTransformer; print('Downloading model...'); model = SentenceTransformer('$FACT_EMBEDDING_MODEL'); print('Model downloaded successfully')" \
    ; else \
    echo "Fact system disabled, skipping model download" \
    ; fi

# ───────────── builder (deps) ─────────────
# Build context: repo root (docker build -f api/Dockerfile .)
FROM python:3.13-slim AS builder
ARG DEV_MODE=false
# ARG ENABLE_FACT_SYSTEM=true
ENV PIP_DISABLE_PIP_VERSION_CHECK=on PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 PIP_ROOT_USER_ACTION=ignore

WORKDIR /opt/app
COPY api/pyproject.toml api/uv.lock ./
RUN --mount=type=cache,id=pip-cache,target=/root/.cache/pip,sharing=locked \
    --mount=type=cache,id=uv-cache,target=/root/.cache/uv,sharing=locked \
    pip install --upgrade pip uv \
    && (if [ "$DEV_MODE" = "true" ]; then uv sync --frozen --no-install-project --no-editable; else uv sync --frozen --no-dev --no-install-project --no-editable; fi)


FROM busybox:latest AS busybox-stage

# ───────────── runtime ─────────────
FROM python:3.13-slim
RUN useradd -ms /bin/bash worker
WORKDIR /home/worker/api

ENV PATH="/home/worker/api/venv/bin:${PATH}" \
    HF_HOME=/home/worker/api/hf-cache

# Install reporting deps: pandoc and LaTeX engine with required packages
RUN apt-get update && apt-get install -y \
    pandoc \
    texlive-latex-base \
    texlive-latex-recommended \
    texlive-latex-extra \
    texlive-fonts-recommended \
    && rm -rf /var/lib/apt/lists/*

COPY --from=busybox-stage --chown=worker:worker /bin/busybox /usr/local/bin/busybox
RUN ln -s /usr/local/bin/busybox /usr/local/bin/wget

# cached HF model – independent of app deps
COPY --from=embedding-model --chown=worker:worker /opt/hf-cache ./hf-cache

# venv with app deps
COPY --from=builder --chown=worker:worker /opt/app/.venv  ./venv

# App sources (context = repo root)
COPY api/ .
COPY config/ ./config/

# Config paths for container (config is at api/config/)
ENV AGENT_CONFIG_PATH=config/agent-config.json \
    SQL_AGENT_CONFIG_PATH=config/sql-agent-config.json \
    DB_SEED_FILE_PATH=config/db-seed.json \
    REPORT_CONFIG_PATH=config/report/config/default/config.json \
    REPORT_MAPPING_CONFIG_PATH=config/report/mapping_config.json \
    TAG_MAPPING_CONFIG_PATH=config/report/tag_mapping_config.json

# Create reports and logs directories with proper ownership (worker runs non-root)
RUN mkdir -p /home/worker/api/reports /home/worker/api/logs && chown -R worker:worker /home/worker/api/reports /home/worker/api/logs

USER worker

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8000"]
