# AdventureWorks DSPy Demo

A fully local, Dockerized conversational analytics application that answers natural-language questions over the **AdventureWorks** sample database using a **DSPy** multi-agent pipeline.

Adapted from the `vivid_cloud_agentic_colab` architecture, with:

- **No AWS dependencies** — no Cognito, no S3, no SageMaker
- **No authentication** — local JWT mode (mock user)
- **Gemini-only LLM** — single `GEMINI_API_KEY` in a root `.env`
- **Self-contained PostgreSQL** — AdventureWorks OLTP data baked into the postgres image
- **Full agent stack** — planner + SQL, clarification, knowledge RAG, fact learning, and charting sub-agents
- **MLflow** tracing bundled as a local container

## Quickstart

```bash
# 1. Copy the env template and fill in your Gemini API key
cp .env.example .env
$EDITOR .env

# 2. Start everything (first run builds images and loads AdventureWorks data)
make up

# 3. Open the UI
open http://localhost:5173
```

Services:

| Service | URL                      |
| ------- | ------------------------ |
| UI      | http://localhost:5173    |
| API     | http://localhost:8000    |
| MLflow  | http://localhost:5001    |

## Screenshots

Live captures of the demo running locally against the AdventureWorks data.

| | |
| --- | --- |
| **Landing page** with the example prompts as one-click chips | **SQL agent** answering "total sales by month last year" |
| ![Landing](docs/screenshots/01-landing.png) | ![SQL — monthly sales](docs/screenshots/02-sql-monthly-sales.png) |
| **Charting agent** rendering an ECharts stacked bar of sales by territory for the most recent quarter | **Knowledge agent** answering "online vs reseller orders" from the ingested markdown docs |
| ![Chart — territory by month](docs/screenshots/03-chart-territory-by-month.png) | ![Knowledge — online vs reseller](docs/screenshots/04-knowledge-online-vs-reseller.png) |

## Example Prompts

- "What were total sales by month last year?"
- "Show me a stacked bar chart of sales by territory by month for the most recent full quarter."
- "Which sales territory had the highest revenue last year?"
- "Top 10 products by units sold in the most recent year."
- "Which customers have placed the most orders?"

> **Note on dates.** The bundled lorint/AdventureWorks-for-Postgres port
> shifts every order date forward to install time, so the dataset's year
> range depends on when the `postgres` image was built (it's roughly the
> current year back ~3 years). Use relative phrasing ("last year", "most
> recent quarter") rather than hardcoding a calendar year like `2013`.

## Commands

Run `make help` for the full list.

## Troubleshooting

### "Missing required configuration: apiHost" in the UI console
The UI reads `window.globalConfig.apiHost` from `public/appConfig.js`, which
`scripts/generate-config.js` writes at build time from the `API_HOST` env
var. If you're running `npm run dev` outside Docker and see this error, make
sure `API_HOST` is exported (the `dev` script hard-codes
`http://localhost:8000`, but a stale `appConfig.js` from a prior build can
still override it). Delete `ui/public/appConfig.js` and rerun `npm run dev`.

### The API container exits with "GEMINI_API_KEY not set"
DSPy fails fast if the Gemini API key is missing. Edit `.env` and set
`GEMINI_API_KEY=...`, then `make restart api`. The demo only supports
Gemini (`gemini-2.5-pro` for the SQL agent, `gemini-2.5-flash` for the
planner); there is no OpenAI or Anthropic fallback path.

### "port is already allocated" on `make up`
The compose file binds the host ports **5173 (UI)**, **8000 (API)**,
**5001 (MLflow)**, and **54320 (postgres)**. On macOS, port 5000 is
frequently claimed by AirPlay Receiver, which is why MLflow is remapped to
5001 on the host. If any of the other ports clash with something already
running, either stop that process or edit the port mappings in
`local/docker-compose.yml`.

### `ERROR: extension "vector" is not available` in postgres logs
The demo uses the `pgvector/pgvector:pg16` base image (see
`docker/postgres/Dockerfile`), which ships the `vector` extension. If you
see this error, you're likely running against a vanilla `postgres:16` image
— rebuild the postgres service explicitly with
`make build postgres && make up`, or delete the named volume with
`make clean && make up` to force a reload of the bundled AdventureWorks
data into a fresh pgvector-enabled database.

### Alembic migration errors on first boot
The chat-history migration chains onto the fact-system revision. If you
edited migrations locally and broke the chain, `alembic upgrade head` will
bail with `KeyError: '<revision>'`. Run `alembic history` inside the API
container (`make shell api` then `cd /app && alembic history`) to inspect
the chain, and make sure each migration's `down_revision` points at the
tip of the previous step.

### Fact system / knowledge retrieval returns nothing
Both systems write to `pgvector` tables inside the **app DB** (not the
AdventureWorks DB). On a truly clean checkout the tables are empty — the
knowledge system backfills from `api/src/knowledge/*.md` on API startup,
and the fact system populates `fact_learning_queue` only as users
interact with the chat. If the knowledge search is empty, check the API
logs for `knowledge_ingest` entries during startup.

## Architecture

See [docs/architecture.md](./docs/architecture.md).
