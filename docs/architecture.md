# Architecture

A short tour of how the AdventureWorks DSPy demo is wired up — which
services talk to which, which agents run inside the API, and where each
config file is consumed.

## Service topology

All four services run in a single Docker Compose project
(`local/docker-compose.yml`) on the `app-network` bridge network. A single
root `.env` file is shared by every service.

```
┌───────────────────────┐      ┌───────────────────────┐
│   UI (Vite / React)   │      │       Developer       │
│   port 5173 (host)    │◀────▶│   http://localhost    │
└──────────┬────────────┘      └───────────────────────┘
           │ SSE /private/rag/stream
           ▼
┌───────────────────────┐      ┌───────────────────────┐
│   API (FastAPI + DSPy)│─────▶│   MLflow (local)      │
│   port 8000 (host)    │      │   port 5001→5000      │
│                       │      └───────────────────────┘
│  planner              │
│  ├ sql_agent          │─────▶┌───────────────────────┐
│  ├ clarification      │      │  PostgreSQL (pg16 +   │
│  ├ knowledge          │─────▶│  pgvector)            │
│  ├ fact               │─────▶│  54320 (host)         │
│  └ charting           │      │  ┌─ postgres (app DB) │
└───────────────────────┘      │  └─ adventureworks    │
                               └───────────────────────┘
```

| Container      | Image                                     | Host port | Purpose                                                   |
| -------------- | ----------------------------------------- | --------- | --------------------------------------------------------- |
| `aw-dspy-ui`   | `adventureworks-dspy-demo/ui:local`       | 5173      | Vite dev server — local-only chat client                  |
| `aw-dspy-api`  | `adventureworks-dspy-demo/api:local`      | 8000      | FastAPI + DSPy multi-agent backend                        |
| `aw-dspy-postgres` | `adventureworks-dspy-demo/postgres:local` (pgvector/pg16) | 54320 | Two logical DBs — `postgres` (app) and `adventureworks` (OLTP) |
| `aw-dspy-mlflow` | `ghcr.io/mlflow/mlflow:v2.17.2`         | 5001      | MLflow tracking server (SQLite backend + file artifacts)  |

MLflow is remapped to **5001** on the host because macOS AirPlay Receiver
grabs port 5000.

## Agent pipeline

The planner fans requests out to five sub-agents and stitches the
responses back into a single streaming answer. Everything lives under
`api/src/agents/`.

```
            user question
                  │
                  ▼
           ┌──────────────┐
           │   planner    │   gemini-2.5-flash
           └──────┬───────┘
                  │ routes to ≥1 sub-agent per turn
   ┌──────────────┼──────────────┬──────────────┬──────────────┐
   ▼              ▼              ▼              ▼              ▼
┌──────┐   ┌──────────────┐ ┌──────────┐   ┌──────┐      ┌──────────┐
│ sql  │   │ clarification│ │knowledge │   │ fact │      │ charting │
│agent │   │    agent     │ │  agent   │   │agent │      │  agent   │
└──┬───┘   └──────────────┘ └────┬─────┘   └──┬───┘      └────┬─────┘
   │                             │            │               │
   ▼                             ▼            ▼               ▼
adventureworks OLTP      knowledge markdown  fact_learning  echarts
(pgvector/pg16)         (api/src/knowledge/  _queue (app    spec
                        → pgvector in app DB) DB)
```

- **planner** (`agents/planner/`) — picks which sub-agent to invoke next
  and decides when the plan is complete. Budget-capped by
  `MAX_PLANNING_TURNS`.
- **sql_agent** (`agents/sql_agent/`) — generates SQL against the
  AdventureWorks OLTP schema using `gemini-2.5-pro`. The allow-list of
  tables comes from `config/sql-agent-config.json` and is keyed on the
  `adventureworks_sales` use case.
- **clarification** — asks follow-up questions when the planner can't
  resolve intent.
- **knowledge_agent** (`agents/knowledge_agent/`) — RAG over the markdown
  notes in `api/src/knowledge/` (loaded into pgvector on API startup).
- **fact system** — captures interesting facts from agent answers into
  `fact_learning_queue`, which can be curated and promoted into the
  knowledge base.
- **charting_agent** (`agents/charting_agent/`) — wraps the legacy
  LangGraph `WorkflowManager` (see `agents/my_agent/`) to turn tabular
  results into ECharts specs. LangGraph is kept specifically for this
  pipeline.

## Data stores

Two logical databases live inside a single postgres container:

- **`postgres`** — the *app DB*. Holds chat history, fact-system tables,
  token usage tracking, and the `pgvector` extension with the knowledge
  embedding table. Alembic migrations live in `api/migrations/`.
- **`adventureworks`** — the *OLTP DB*. Created + populated by the
  initdb scripts in `docker/postgres/initdb/` using the lorint/AdventureWorks
  SQL and CSVs baked into the postgres image. The SQL agent connects here
  but never writes — `safety.allowedOperations` in the config locks it to
  `SELECT`.

MLflow persists its SQLite backend and file artifacts on the separate
`mlflowdata` volume.

## Where each config file is consumed

| File                                    | Consumer                                                                 |
| --------------------------------------- | ------------------------------------------------------------------------ |
| `.env` (root)                           | Shared by all four compose services — Gemini key, DB DSNs, feature flags |
| `config/agent-config.json`              | Planner — sub-agent registry, descriptions, routing hints                |
| `config/sql-agent-config.json`          | SQL agent — use cases, table allow/deny lists, safety rules, query limits|
| `data/domain-knowledge.md`              | SQL agent — loaded verbatim into the DSPy signature docstring            |
| `api/src/knowledge/*.md`                | Knowledge agent — ingested into pgvector on API startup                  |
| `api/pyproject.toml` / `api/uv.lock`    | API container dependency resolution (uv)                                 |
| `api/migrations/versions/*.py`          | Alembic — app-DB schema (chat, facts, knowledge, token usage)            |
| `api/pytest.ini`                        | pytest — testpaths, markers, async mode                                  |
| `ui/public/appConfig.js.template`       | UI build — interpolated at build time with `API_HOST`                    |
| `ui/scripts/generate-config.js`         | UI build — writes `public/appConfig.js` from the template                |
| `docker/postgres/Dockerfile`            | Postgres image — pgvector/pg16 + AW initdb scripts                       |
| `docker/postgres/initdb/*`              | Postgres first-boot — creates both logical DBs + loads AW data           |
| `local/docker-compose.yml`              | Orchestration — service graph, ports, volumes, healthchecks              |

## Exposed ports (host → container)

| Host port | Service   | Purpose                             |
| --------- | --------- | ----------------------------------- |
| 5173      | ui        | Vite dev server                     |
| 8000      | api       | FastAPI + DSPy backend              |
| 5001      | mlflow    | MLflow tracking UI (container 5000) |
| 54320     | postgres  | Both logical DBs (container 5432)   |

## Auth

Local-only. The API runs with `JWT_AUTH_MODE=local` and
`utilities/jwt.py` injects a mock `local_user` claim when no
`Authorization` header is present. The UI never sends a bearer — it used
to wrap AWS Amplify / Cognito in the upstream repo, but that path is
fully stripped (see `ui/src/lib/auth.ts`, which returns a mock token).
