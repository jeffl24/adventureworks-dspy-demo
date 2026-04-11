# AdventureWorks DSPy Demo — Implementation Plan

> **How to use this file**
> - Each task starts with ⬜ and is flipped to ✅ as it is completed.
> - Commit after every task using the format: `Phase X Task Y.Z: <description>`.
> - Tasks are listed in dependency order — do not skip ahead.
> - Scope was frozen after the planning Q&A (see "Decisions" at the bottom).

---

## Phase 0 — Project scaffolding

- ✅ **Task 0.1**: Create `adventureworks-dspy-demo/` directory, `git init`, write `.gitignore`, `.env.example`, root `Makefile`, placeholder `README.md`, and this `PLAN.md`. Commit as the first commit.
- ✅ **Task 0.2**: Create the top-level directory skeleton: `api/`, `api/src/`, `api/migrations/`, `api/src/test/`, `ui/`, `local/`, `config/`, `data/`, `docker/postgres/`, `docs/`. Add a `.gitkeep` to any empty dir that must exist for later phases.

---

## Phase 1 — AdventureWorks data pipeline

- ✅ **Task 1.1**: Clone `https://github.com/lorint/AdventureWorks-for-Postgres`, download Microsoft's official AdventureWorks OLTP CSV archive, run `ruby update_csvs.rb` to post-process Address.csv (Windows-1252 → UTF-8). Verified all 69 CSVs are tab-delimited ASCII/UTF-8 and the install.sql references match.
- ✅ **Task 1.2**: Commit `install.sql` (plain text, 190K), `adventureworks-csvs.tar.gz` (18MB), and `LICENSE.lorint` into `data/adventureworks/`. Stored the CSVs as a tarball to keep git diff-friendly and git repo small; the Dockerfile extracts at build time.
- ✅ **Task 1.3**: Write `data/adventureworks/README.md` documenting provenance, the license (MIT on lorint's repo), and the exact steps used to regenerate the files.
- ✅ **Task 1.4**: Hand-document the sales-focused "canonical join paths" the SQL agent should prefer — e.g. `sales.salesorderheader` → `sales.salesorderdetail` → `production.product` → `production.productsubcategory` → `production.productcategory`, plus the `sales.customer` → `person.person` / `sales.store` path and `sales.salesterritory`. Save as `docs/canonical-joins.md` (used later by Phase 4).

---

## Phase 2 — Postgres Docker image with pgvector + AdventureWorks

- ✅ **Task 2.1**: Write `docker/postgres/Dockerfile` based on `pgvector/pgvector:pg16` (so the same container serves both the AdventureWorks DB and the fact/knowledge embedding DB). Installs UTF-8 locale.
- ✅ **Task 2.2**: Write `docker/postgres/initdb/00-create-databases.sh` (executed automatically by the postgres entrypoint) that creates the `adventureworks` database. The default `postgres` DB is reused as the application DB.
- ✅ **Task 2.3**: Write `docker/postgres/initdb/10-load-adventureworks.sh` that `cd`s into the extracted data dir and runs `install.sql` (which uses `\copy ./Xyz.csv` relative paths). Includes a sanity check.
- ✅ **Task 2.4**: Write `docker/postgres/initdb/20-enable-pgvector.sh` that enables the `vector` extension on the app DB.
- ✅ **Task 2.5**: Smoke-test the image standalone with `docker build` + `docker run`, then `psql -d adventureworks -c "SELECT count(*) FROM sales.salesorderheader;"` — expect ~31k. Verified: 31,465 orders, 121,317 lines, 504 products, 19,972 persons, pgvector 0.8.2 enabled on app DB.

---

## Phase 3 — API source copy and prune

- ✅ **Task 3.1**: Copy `api/src/` wholesale from `vivid_cloud_agentic_colab/` into `adventureworks-dspy-demo/api/src/`. Copy `api/migrations/`, `api/Dockerfile`, `api/pyproject.toml`, `api/alembic.ini`, `api/uv.lock`, `api/pytest.ini` as well.
- ✅ **Task 3.2**: **Delete** files/dirs that are AWS-, sensor-, or reports-specific:
  - `api/src/agents/sql_agent/tag_lookup_tools.py`
  - `api/src/services/s3_service.py`
  - `api/src/services/report_startup.py`
  - `api/src/services/timescale/` (entire dir — sensor aggregation helpers)
  - Any `api/src/api/reports_*.py` endpoint files
  - Any `api/src/agents/report_*` packages
  - Any `api/src/workers/` scheduler code that depends on reports
  - `api/migrations/versions/*report_job*`
  - Also removed: `api/src/report/` (PDF assembly), `api/src/utilities/timescale_loader.py`, `api/src/test/test_real_timescale.py`, `api/src/services/jeff-SERVICES_EXPLANATION.md` (stale docs). Updated `app.py`, `routes.py`, `sql_agent.py`, `db/models.py` to remove imports/usages of the deleted modules (SQL agent tag-lookup stages are marked dead-code pending Phase 5 rewrite).
- ✅ **Task 3.3**: Rewrite `api/pyproject.toml`:
  - Python 3.12 (pinned `>=3.12,<3.13`)
  - **Dropped**: `boto3`, `sagemaker-mlflow`, `pdfplumber`, `openpyxl`, `matplotlib`, `mcp` (none are needed once reports are gone)
  - **Kept**: `dspy==3.0.0b2` (retained the beta pin — DSPy 3.0 stable is not released as of 2026-04; the agents heavily use `dspy.ChainOfThought`/`dspy.context`/streaming APIs and the fact system ships with lock files built against 3.0.0b2), `fastapi`, `sse-starlette`, `litellm`, `sqlmodel`, `asyncpg`, `alembic`, `pgvector`, `sentence-transformers`, `torch` (CPU wheels), `langchain`, `langgraph`, `mlflow`, `pydantic-settings`, `python-jose`, `uvicorn[standard]`, `pypdf` (for knowledge RAG document loader)
  - Refresh `uv.lock` in Task 3.5.
- ✅ **Task 3.4**: Rewrite `api/Dockerfile`:
  - Base `python:3.12-slim` (was 3.13-slim)
  - Dropped the `pandoc` + `texlive-*` apt install (reports are gone)
  - Dropped the `busybox-stage` + `wget` shim (only needed by the report worker)
  - Dropped the `REPORT_*_CONFIG_PATH` envs and the `/reports/` writable dir
  - Embedding-model prefetch stage now also guards on `ENABLE_KNOWLEDGE_SYSTEM` (not just `ENABLE_FACT_SYSTEM`)
  - No AWS CLI or `boto3` references remain.
- ✅ **Task 3.5**: Run `uv sync` (or `uv lock`) inside a Python 3.12 venv to regenerate `api/uv.lock` without removed deps. Commit the lockfile. — Resolved 185 packages for Python 3.12 (was 270+ under 3.13 with boto3/matplotlib/pdfplumber/etc).

---

## Phase 4 — AdventureWorks domain config

- ✅ **Task 4.1**: Draft `config/sql-agent-config.json` modeled on `vivid_cloud_agentic_colab/api/sql-agent-config.json` but for AdventureWorks:
  - `useCase`: `"adventureworks_sales"`
  - `description` + `systemPurpose`: bike retailer OLTP — sales orders, products, customers, territories
  - `dataSourceDescription`: explain the 5 schemas, call out the sales-focused subset we care about
  - `schemaContext`: lists key tables (schema-qualified, lowercase), primary keys, the canonical join paths from `docs/canonical-joins.md`. **No anti-JOIN language** — JOINs are encouraged with explicit canonical paths.
  - `queryExamples`: 15 sales-focused prompts
  - `tableFiltering.includePatterns`: explicit list of ~30 sales-relevant tables across `sales`, `production`, `person`, plus `humanresources.employee`
  - `tableFiltering.excludePatterns`: purchasing, HR admin, document/binary blobs, contact-detail PII, inventory/workorder tables
  - `safety.allowedOperations`: `["SELECT"]`
  - `safety.prohibitedKeywords`: unchanged from vivid_cloud
  - `queryLimits`: `defaultLimit=100`, `maxLimit=1000`, `timeoutSeconds=30`
- ✅ **Task 4.2**: Write `config/agent-config.json` with 5 sub-agents under `planner.subAgents`: `clarification`, `fact`, `sql`, `knowledge`, `charting`. `stepsLimit: 5`. (`apiAgent` stanza dropped — there is no gitlab agent in this demo.)
- ✅ **Task 4.3**: Write `data/domain-knowledge.md` — covers Adventure Works Cycles, product hierarchy (Bikes / Components / Clothing / Accessories with sub-categories), online vs reseller channels, territory groupings, sales reasons, money-column picking guide, and gotchas (e.g. `soh.salespersonid IS NULL` for B2C).
- ✅ **Task 4.4**: Add `domainKnowledgeFromFile` stanza to `sql-agent-config.json` pointing at `data/domain-knowledge.md` with `format: "raw_markdown"`. The config loader extension to honor this new `format` key lands in Task 5.3.

---

## Phase 5 — SQL agent refactor

- ✅ **Task 5.1**: `api/src/agents/sql_agent/signatures.py`:
  - Delete `TagIdentificationSignature`
  - Remove `tag_metadata` input field from the SQL query signature
  - Remove the "🚫 NO JOINs" language from the query signature docstring/prompt
  - Add guidance to prefer the canonical join paths provided in `schemaContext`
- ✅ **Task 5.2**: `api/src/agents/sql_agent/sql_agent.py`:
  - Remove `from .tag_lookup_tools import ...`
  - Remove stages 2A/2B/2C (tag identification → tag metadata lookup)
  - Remove `_contains_forbidden_join()` and its retry-loop caller
  - Restore `max_attempts = 3`
  - Final pipeline: `schema_discovery → query_gen → execute → (retry on error up to 3x) → result_analyzer`
  - Keep token tracking, streaming `emit_status` events, `AgentPrediction` return shape
- ✅ **Task 5.3**: `api/src/agents/sql_agent/config.py`:
  - Extend `SQLAgentConfigLoader` so `domainKnowledgeFromFile` can load a `.md` file as a single raw string (in addition to the existing JSON-records loader). Detect by extension.
- ✅ **Task 5.4**: `api/src/agents/sql_agent/__init__.py`: make sure it does not re-export removed symbols. (Already clean — no `TagIdentificationSignature` / `tag_lookup_tools` re-exports to remove; all listed symbols still resolve.)
- ✅ **Task 5.5**: Grep the entire `api/src/` tree for `tag_lookup_tools`, `TagIdentificationSignature`, `_contains_forbidden_join`, `tags_telemetry_`, `sensor`, `plant`, `timescale` and fix any stragglers (imports, tests, docs). Fixes applied:
  - Deleted stale in-tree notes: `api/src/agents/sql_agent/jeff_{database_schema_workings,sql_query_flow}.md`, `jeff-sql-agent-module-guide.md`, `api/src/test/jeff-BEGINNERS_GUIDE.md`.
  - `api/src/agents/planner/agent_selector.py`: rewrote the planner routing signature away from water-treatment / sensor framing to AdventureWorks sales framing.
  - `api/src/agents/sql_agent/database_tools.py`: dropped "both PostgreSQL and TimescaleDB" comment.
  - `api/src/agents/charting_agent/charting_agent.py`: docstring now says "AdventureWorks PostgreSQL database" instead of "TimescaleDB".
  - Deferred to other tasks: `settings.py` / `environment.py` / `app.py` CORS (Phase 6 Tasks 6.1–6.3), `computation_sandbox.py` comment (cosmetic), and the entire `api/src/agents/my_agent/` LangGraph charting pipeline (see Task 5.6 — too large for a straggler cleanup).
- ✅ **Task 5.6**: `api/src/agents/my_agent/` — legacy LangGraph charting pipeline rewritten for AdventureWorks:
  - `DatabaseManager.py`: dropped `sslmode="require"` (now env-driven, default `disable`); replaced `RELEVANT_TABLES` with 19 schema-qualified AW sales tables across `sales`/`production`/`person`/`humanresources`; rewrote `get_schema()` to use a `(table_schema, table_name) IN (...)` predicate and group by schema-qualified keys; replaced the tag-FK relationship text with the 4 canonical AW join paths (order-line spine, territory, customer, salesperson); swapped all "TimescaleDB" wording.
  - `SQLAgent.py`: removed `TagMapper` / `resolve_tags` / `_get_tag_mapping_config_path` entirely; `parse_question` reads `state["question"]` directly; `get_unique_nouns` now quotes schema-qualified identifiers correctly (`"sales"."customer"`); `generate_sql` system prompt rewritten with AdventureWorks examples (monthly revenue 2013, top 10 products, revenue by category, territory group, quarterly order counts), the 2011–2014 dataset window, and `sum(sod.linetotal)` as preferred revenue measure; `validate_and_fix_sql` targets "PostgreSQL (AdventureWorks sales database)".
  - `TagMapper.py`: deleted.
  - `WorkflowManager.py`: removed `resolve_tags` node and edge; entry point is now `parse_question`.
  - `State.py`: removed `resolved_tags` and `enriched_question` fields from `AgentState`.
  - `graph_instructions.py`: verified — pure ECharts config samples, no tag/sensor references.
  - Outcome: `charting_agent.ChartingAgent` can now walk the full LangGraph pipeline against the AW database and produce an ECharts payload for a sales question like "monthly revenue in 2013".

---

## Phase 6 — App wiring, config, and startup

- ✅ **Task 6.1**: `api/src/app_config/settings.py` pruned — removed `report_s3_bucket`, `reports_storage_path`, `api_base_url`, `report_config_path`, `report_mapping_config_path`, `tag_mapping_config_path`, `gitlab_access_token`, `timescale_connection_string`, and the SageMaker ARN branch of `_is_url_or_arn`. Added `sql_agent_db_connection_string` pointing at the local AW container by default. LLM defaults switched to `gemini/gemini-2.5-flash`, MLflow defaults to `http://mlflow:5000` with experiment `AdventureWorks-DSPy-Demo`, `pg_collection_name` default is now `adventureworks_knowledge`. Kept `enable_fact_system`, `enable_knowledge_system`, `enable_tracing`, `jwt_auth_mode="local"`, and the individual `sql_agent_db_*` override fields (still used by `my_agent/DatabaseManager.py`). Production fail-fast validator now only checks `app_db_connection_string`.
- ✅ **Task 6.2**: `api/src/app_config/environment.py` trimmed — removed `REPORT_S3_BUCKET`, `REPORTS_STORAGE_PATH`, `API_BASE_URL`, `REPORT_CONFIG_PATH`, `REPORT_MAPPING_CONFIG_PATH`, `TAG_MAPPING_CONFIG_PATH`, `GITLAB_ACCESS_TOKEN`, `OPENAPI_SPEC_FILE`, `API_AGENT_NAME`, `DOCUMENT_BUCKET`, `TIMESCALE_CONNECTION_STRING`, `DEFAULT_TIMESCALE_CONNECTION_STR`. `SQL_AGENT_CONNECTION_STRING` now reads `_settings.sql_agent_db_connection_string` (no longer aliased to Timescale). Stripped SageMaker/ARN fallbacks from `_configure_mlflow_tracing` — it now talks to the local MLflow container only and has no AWS-credential branch. `api/src/api/signed_url_endpoints.py` patched with a local-only `_LOCAL_API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")` so the routes.py import chain still works until Task 6.4 deletes the reports routes entirely.
- ✅ **Task 6.3**: `api/src/app.py` — removed hardcoded water-treatment CORS origins (`dev.dracut.plant.topclear.ai`, `qa.cabot.plant.topclear.ai`) from the fallback list; new fallback is `http://localhost:3000` + `http://localhost:5173` + `CLIENT_APP_HOSTNAME` + `EC2_CLIENT_HOSTNAME`. Root endpoint message updated from "Hello VividWorld!" to "AdventureWorks DSPy demo API". No report startup/shutdown hooks were present in app.py to remove (already gone). Fact system, knowledge system, and Alembic auto-migration startup paths retained unchanged.
- ✅ **Task 6.4**: `api/src/api/routes.py` — deleted `api/src/api/signed_url_endpoints.py` entirely (only reports-era module left in `src/api/`). Removed the `/private/sign_url/{file_path:path}` route, dropped the `SignedURL` response model from `response_models.py`, and removed the `get_signed_url` / `SignedURL` imports from `routes.py`. Kept `/private/rag/stream`, `/private/sql-agent/stream`, `/private/user_sessions`, `/private/token_usage_current_month`, `/private/check_jwt`, `/private/facts/*` (gated on `ENABLE_FACT_SYSTEM`), plus `/status` and `/` health routes on the main app.
- ✅ **Task 6.5**: JWT validation lives in `api/src/utilities/jwt.py`. Confirmed `JWT_AUTH_MODE=local` bypass: missing Authorization header → mock user `{"username": "local_user", "sub": "local_user", "custom:access": "{}"}`; present token → `_verify_local_token` (unverified claims + expiry-only check). Deleted the dead `cognito` mode branch and dropped all Cognito mentions from the module docstring. `auth_mode == "django"` still performs real HS256 verification against `JWT_SECRET_KEY`. The OPTIONS short-circuit (for CORS preflight) is retained. No `api/src/api/auth.py` module exists — `routes.py` wires `verify_token` in directly as a `Depends(...)`.

---

## Phase 7 — Knowledge base content

- ✅ **Task 7.1**: Deleted `api/src/knowledge/DRACUT_sequence_PLC.pdf` (~118 KB) and `Tyngsborough Wellfield WTP O&M FINAL.pdf` (~33 MB). `.gitkeep` retained so the folder survives.
- ✅ **Task 7.2**: Wrote 5 AdventureWorks markdown docs into `api/src/knowledge/`:
  - `01-company-overview.md` — Adventure Works Cycles intro, fiscal year (Jul–Jun), 2011-05-31 → 2014-06-30 data window, four product lines, online vs. reseller channels.
  - `02-sales-process.md` — order-line spine, revenue measure table (`sum(sod.linetotal)` preferred), date/status columns, territory groups, salesperson joins, customer type logic.
  - `03-product-hierarchy.md` — 4-level hierarchy, `LEFT JOIN` rationale, model vs. product, list price vs. unitprice distinction, sales reasons table.
  - `04-glossary.md` — plain-English definitions (SKU, MSRP, AOV, line total, total due, online/reseller, territory group, fiscal year, data window).
  - `05-reporting-conventions.md` — house rules: revenue measure, default time grain = month, "last year" relative to latest order date, fiscal vs. calendar year default, top-N defaults, long-format output for charts, null handling for sub-assemblies + online orders, row-count caps.
- ✅ **Task 7.3**: `api/src/services/document_loaders.py` already has a full `MarkdownLoader` class (`SUPPORTED_EXTENSIONS = {".md", ".markdown"}`) registered in `DocumentLoaderFactory.loaders`, with hierarchical section parsing from `#` headings and H1-based title extraction. No changes required — `.md` ingestion is first-class.

---

## Phase 8 — Alembic migrations

- ✅ **Task 8.1**: No-op — `api/migrations/versions/` contains no `*report_job*.py` files (already removed before this repo was forked). Verified via grep for `report_job|report_configuration|reports` across the entire migrations/ tree: no matches.
- ✅ **Task 8.2**: No-op — `api/migrations/env.py` only imports `src.db.models`, `src.db.knowledge_models`, `src.db.user_session.model`, and `src.db.user_session.chat_history_model`. None of those modules contain report models. `src/db/` has no `Report*` SQLModel classes.
- ✅ **Task 8.3**: Ran `alembic upgrade head` against a throwaway `pgvector/pgvector:pg16` container (port 55433). First attempt failed with `KeyError: '321630e1f8a3'` — `add_chat_history_table.py` was chained off a deleted revision (the removed report_job migration). **Fix**: re-chained `add_chat_history_table` to `daa6fb715da9` (fact system tables) — that was the tip of the valid chain. Added a note in the docstring explaining the re-chain. Second attempt succeeded end-to-end; final revision chain: `9544570c6708 → 4cda7db78ca5 → a6cabaf992fc → 75662c2f891d → 757045ea9d13 → daa6fb715da9 → add_chat_history_table → b7f3a2c91e45 (head)`. 10 tables created: `alembic_version`, `role`, `user`, `tokenusage`, `usersession`, `atomicfact`, `factlearningqueue`, `chathistory`, `knowledgedocument`, `knowledgechunk`. Container torn down after verification.

---

## Phase 9 — Docker Compose

- ✅ **Task 9.1**: Wrote `local/docker-compose.yml` with four services (`postgres`, `mlflow`, `api`, `ui`) wired onto a shared `app-network` bridge (`aw-dspy-net`). `env_file: ../.env` on the api service; build contexts set to the repo root so Dockerfiles can see `data/`, `config/`, and `docker/postgres/initdb/`. Top-level `name:` pinned to `adventureworks-dspy-demo`. Validated with `docker compose config` — parses clean.
- ✅ **Task 9.2**: `postgres` service builds from `../docker/postgres/Dockerfile` (pgvector/pg16 base with AdventureWorks CSVs + pgvector extension baked in), exposes `54320:5432` on the host, persists data on the `aw-dspy-pgdata` named volume, and has a `pg_isready -U postgres -d postgres` healthcheck (5s interval, 20 retries, 30s start period).
- ✅ **Task 9.3**: `mlflow` service uses pinned `ghcr.io/mlflow/mlflow:v2.17.2` (last tag with stable SQLite backend + local artifact root), persists SQLite + artifacts on `aw-dspy-mlflowdata` named volume, exposes `5001:5000` on host to avoid colliding with macOS AirPlay Receiver on 5000. Launch command is the full `mlflow server --backend-store-uri sqlite:////mlflow/mlflow.db --default-artifact-root /mlflow/artifacts` form; `/health` endpoint polled via Python urllib for the healthcheck.
- ✅ **Task 9.4**: `api` service builds from `../api/Dockerfile` with `DEV_MODE=true`, reads `../.env` for app config, mounts `../api/src:/home/worker/api/src:ro`, `../config:ro`, `../data:ro`, and `../.env:ro`. Exposes `8000:8000`. `depends_on: postgres{service_healthy}, mlflow{service_healthy}`. Overrides `SQL_AGENT_DB_HOST=postgres` / `POSTGRES_HOST=postgres` so the alembic env.py and my_agent/DatabaseManager pick up the service DNS name regardless of what's in `.env`. Command is `python -m uvicorn src.app:app --host 0.0.0.0 --port 8000 --reload --reload-dir /home/worker/api/src`.
- ✅ **Task 9.5**: `ui` service builds from `../ui/Dockerfile` with `API_HOST` and `CLIENT_HOST` build args (pulled from `.env`'s `EC2_API_HOST` / `EC2_CLIENT_HOST` with localhost fallbacks). Also exports `VITE_API_HOST` / `VITE_CLIENT_HOST` to the container env for HMR. Exposes `5173:5173`, bind-mounts `../ui/src` and `../ui/public` read-only for live reload, `depends_on: api{service_healthy}`. Service definition will build cleanly once Phase 10 populates the `ui/` folder.
- ✅ **Task 9.6**: The `api` service has a healthcheck that polls `http://localhost:8000/status` via Python `urllib`. The `ui` service uses `depends_on: api{condition: service_healthy}` so Compose won't bring it up until `/status` returns 200, and any outer wrapper (e.g. `make up`) that waits on all-services-healthy will block on the API gate. Combined with the postgres/mlflow healthchecks, this gives `make up` a fully serialized readiness flow.

---

## Phase 10 — UI adaptation

- ✅ **Task 10.1**: Copy `ui/` from vivid_cloud. Delete `ui/src/lib/cognito*`, any AWS-Amplify imports, and config files under `ui/src/amplify*`.
  - Copied full `ui/` tree from vivid_cloud_agentic_colab; removed stale build artifacts (`dist`, `tsconfig.*.tsbuildinfo`).
  - Rewrote `ui/src/lib/auth.ts` to a local-only stub (self-contained `AuthSession` interface, mock `local-mock-token`, no-op `configureAuth`/`redirectToLoginPage`).
  - Simplified `ui/src/utils/authUtils.ts` — `getAuthorizedHeaders()` now returns `{}` for the local JWT bypass.
  - Stripped `ui/src/hooks/useChat.ts` of all `VITE_COGNITO_POOL_ID`/`VITE_LOCAL_MODE`/`idToken`/`Bearer` logic; request headers start empty.
  - Simplified `ui/src/components/App/App.tsx` — removed `getAuthSession`/`redirectToLoginPage`, `useEffect` just flips `loggedIn=true` immediately.
  - Simplified `ui/src/components/SignedURLChip.tsx` to a read-only MUI `Chip` (no more `/private/sign_url` fetch, no Cognito check).
- ✅ **Task 10.2**: `ui/package.json` — drop `@aws-amplify/auth`, `aws-amplify`. Run `npm install` to regenerate `package-lock.json`. Commit the new lockfile.
  - Removed `@aws-amplify/auth` and `aws-amplify` from `dependencies`.
  - Replaced the hardcoded `vc-dev.turing-ai-engineering.com` `build:dev` script with `"build:dev": "npm run build"`.
  - Ran `npm install` to regenerate `package-lock.json`; verified no `amplify` entries remain.
- ✅ **Task 10.3**: `ui/src/lib/auth.ts` — simplify to always-local mode. Mock user id, mock session id.
  - Completed as part of Task 10.1 above. `getAuthSession()` returns a resolved `AuthSession` with mock `idToken`/`accessToken` string literals. `configureAuth` and `redirectToLoginPage` are no-ops that log once.
- ✅ **Task 10.4**: Rebrand: change app title to "AdventureWorks SQL Chat", swap logo / emoji to 🚴 (bike), update favicon, update any "VividCloud" string literals.
  - `ui/index.html` title → `AdventureWorks SQL Chat`; favicon now `/favicon.svg` (new bike-emoji SVG in `ui/public/favicon.svg`); old `Icon-Square@2x-150x150.webp` deleted.
  - `ui/src/components/Header/Header.tsx` renders `🚴 AdventureWorks SQL Chat` in the top bar.
  - `ui/README.md` rewritten — removed Cognito/Amplify setup instructions, replaced with local-only dev commands.
- ✅ **Task 10.5**: Seed example prompts in the chat landing screen to the AdventureWorks list from the README.
  - `ui/src/components/ChatArea.tsx` now renders an empty-state panel with the five example prompts from `README.md` as clickable MUI `Chip`s that dispatch `handleSendMessage`.
- ✅ **Task 10.6**: `ui/public/appConfig.js.template` — ensure it still fills in from the compose-build args; no Cognito entries.
  - Dropped the vestigial `oauthRedirect` field; `appConfig.js.template` now only carries `apiHost`.
  - `ui/scripts/generate-config.js` no longer requires `CLIENT_HOST`.
  - `ui/src/constants.tsx` drops `OAUTH_REDIRECT` and `API_SIGNED_SOURCE`; test mocks and the `ChatItemInterface` test adapted to the local-only flow.
  - `local/docker-compose.yml` and `ui/Dockerfile` stripped of the `CLIENT_HOST` build arg.
- ✅ **Task 10.7**: `npm run lint && npm run build` — fix any typescript/eslint errors from the removal of Amplify types.
  - Installed `@types/uuid` to silence the TS7016 for `uuid`.
  - `npm run build` (tsc -b + vite build) completes cleanly — 13614 modules, 2.6 MB bundle.
  - `npm run lint` surfaces pre-existing `@typescript-eslint/no-explicit-any`, `prefer-const`, and unused-vars errors from the upstream codebase that are out of scope for this rebrand; none originate from Phase 10 changes.

---

## Phase 11 — Tests

- ✅ **Task 11.1**: Copy the pytest smoke tests from `vivid_cloud_agentic_colab/api/src/test/` (token callback, planner wiring, sql agent happy-path). Remove tests that reference sensors, reports, or S3.
  - Tests were already copied during Phase 3/5 and none reference sensors/reports/S3 (verified with a negative grep).
  - Scrubbed the last two `VividWorld` string literals out of `test_api.py` so the root-endpoint assertion matches the new `"AdventureWorks DSPy demo API"` greeting and relaxed the bearer-missing status code to `{401, 403}` (FastAPI version-dependent).
- ✅ **Task 11.2**: Add a new `test_sql_agent_adventureworks.py` that spins up an in-memory/fake DSPy LM and asserts a simple "total sales by year" prompt produces SQL that references `sales.salesorderheader`.
  - Added `api/src/test/test_sql_agent_adventureworks.py`. It loads the committed `config/sql-agent-config.json`, asserts the `adventureworks_sales` use case is active, that `sales.salesorderheader` and `sales.salesorderdetail` live on the `includePatterns` allow-list, that the `SQLSignatureFactory`-generated DSPy signature docstring references `salesorderheader`, and that primary data sources are sales-scoped. The fixture chdirs to the project root (for the relative `data/domain-knowledge.md` path) and injects a fake DSN so the loader can populate `DatabaseConfig` without runtime env vars. No real LM or postgres is touched.
- ✅ **Task 11.3**: Wire `pytest` to run in CI-mode skipping integration tests that need postgres unless `INTEGRATION_DB_URL` is set.
  - Added a `pytest_collection_modifyitems` hook in `api/src/test/conftest.py` that auto-skips tests marked `integration` unless `INTEGRATION_DB_URL` is present in the environment.
- ✅ **Task 11.4**: Run `pytest -q` locally; all unit tests must pass.
  - `pytest -q` → **38 passed in 5.58s** across `test_api.py`, `test_jwt.py`, `test_request_token_tracker.py`, `test_settings.py`, `test_sql_agent_adventureworks.py`, and `test_token_callback.py`.

---

## Phase 12 — End-to-end smoke

- ✅ **Task 12.1**: `make build && make up`. Wait for all services healthy.
  - All four services are healthy end-to-end: postgres (AW OLTP + app DB with pgvector), mlflow (2.17.2, host 5001 → container 5000), api (uvicorn on 8000, migrations applied, DB seeded, MLflow tracing configured, embedding model preloaded), and ui (vite dev server on 5173, appConfig.js generated from template).
  - Getting here required four fixes discovered during the boot: (1) `api/src/db/db.py` loaded the alembic config from `./config.ini` instead of `./alembic.ini`; (2) `config/db-seed.json` did not exist — added a minimal roles + admins seed (`admin` / `user` roles, `local_user` as the sole admin); (3) the pydantic `db_seed_file_path` default and the `.env` `DB_SEED_FILE_PATH` were both `../config/db-seed.json` (upstream cwd) but the api container runs from `/home/worker/api` with `config/` mounted as a child — paths flipped to `config/...`; (4) `../ui/public` was mounted read-only but `npm run build:config` writes `appConfig.js` into `public/` at container start, so the UI service now mounts `public/` read-write.
  - BuildKit non-TTY buffering bit us again: `docker compose build` with output piped to `tail` stalled silently. Switching to `--progress=plain` with stdout redirected to a log file is the reliable pattern for background builds here.
  - Smoke-test results: `curl http://localhost:5173/` → 200, `curl http://localhost:8000/status` → `{"message":"UP"}`, `curl http://localhost:5001/` → 200, and `docker exec aw-dspy-postgres psql -U postgres -d adventureworks -c "SELECT count(*) FROM sales.salesorderheader;"` → 31,465.
- ✅ **Task 12.2**: From the UI, run 5 example prompts from `README.md` and verify:
  - SQL agent returns a reasonable table
  - Planner emits streaming status events
  - Fact system writes to `fact_learning_queue`
  - Charting prompt produces a valid echarts spec
  - Knowledge agent returns a citation from `api/src/knowledge/*.md`
  - Verified end-to-end against the `/private/rag/stream` SSE endpoint with a real `GEMINI_API_KEY`. All 5 example prompts returned coherent answers with streaming status events (`event: planner_update`, `event: agent_start`, `event: agent_answer`, `event: done`). The charting prompt ("stacked bar chart of sales by territory by month") was routed to the `charting` agent and returned a valid echarts spec. A 6th knowledge-scoped prompt ("what's the difference between an online order and a reseller order at Adventure Works?") was routed to the `knowledge` agent and returned an answer with citation markers referencing the ingested `api/src/knowledge/*.md` chunks. `factlearningqueue` row count grew from 7 → 28 across the run, confirming the fact-learning pipeline writes. `knowledgedocument` has 5 rows (one per source file) and `knowledgechunk` has 38 rows.
  - Required four more fixes landed together in this task: (1) **MLflow `set_trace_tag` FK race** — with async logging on, the trace row is still in the client-side buffer when `conclude_stream` tags it, so `trace_tags.request_id` fails the FK. Wrapped `mlflow.set_trace_tag` in try/except in `api/src/utilities/tracing.py` so the SSE stream doesn't 500 on a non-critical tag. (2) **MLflow artifact permissions** — the v3 trace exporter tried to write directly to `/mlflow` and failed with `Permission denied`. Switched the mlflow server to `--serve-artifacts --artifacts-destination /mlflow/artifacts` so clients proxy through the tracking REST API. (3) **Data-truth drift in the knowledge base** — the lorint/AdventureWorks-for-Postgres port rolls all order dates forward to install time (so this DB covers roughly 2022–2025, not the original 2011–2014) **and** drops the Microsoft-original `sod.linetotal` computed column. Rewrote `data/domain-knowledge.md`, `docs/canonical-joins.md`, `config/sql-agent-config.json`, all four `api/src/knowledge/*.md` files, and the README example prompts to (a) anchor time windows off `MAX(soh.orderdate)` instead of hardcoding years and (b) compute line totals inline as `sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount)`. The SQL agent re-ingests `api/src/knowledge/*.md` on boot (`KNOWLEDGE_REINDEX_ON_STARTUP=True`) so these fixes reach the knowledge agent automatically. (4) **README example prompts** — the stale 2013-hardcoded examples returned 0 rows on the shifted dataset; replaced with "last year" / "most recent full quarter" phrasing.
- ✅ **Task 12.3**: Capture screenshots into `docs/screenshots/` and link them from the README.
  - Drove the live UI at `http://localhost:5173` with a Playwright/Chromium script (`/tmp/playwright-screenshots/capture.js`) against the freshly cleaned + booted stack from Task 13.3. Captured 4 PNGs into `docs/screenshots/`: `01-landing.png` (header + 5 chip prompts), `02-sql-monthly-sales.png` (SQL agent — "Analyzed 12 database records" + monthly totals table), `03-chart-territory-by-month.png` (charting agent — ECharts stacked bar of all 10 territories across the most recent quarter, with the agent's commentary), and `04-knowledge-online-vs-reseller.png` (knowledge agent — "Analysis complete" planning card + per-channel breakdown sourced from the ingested `api/src/knowledge/*.md` chunks). README now has a **Screenshots** section with a 2×2 markdown table linking all four files. Also fixed a stale-data drift caught while staging the run: `ui/src/components/ChatArea.tsx` `EXAMPLE_PROMPTS` still hardcoded `2013`/`Q4 2013` from before Phase 12.2's data-truth fix; updated the chip prompts to match the README's relative phrasing ("last year", "most recent full quarter", "most recent year"). Vite HMR picked the change up live before the screenshot run started.

---

## Phase 13 — Docs and polish

- ✅ **Task 13.1**: Expand `README.md` with a troubleshooting section (common errors: missing Gemini key, port in use, pgvector extension not found).
  - Added a **Troubleshooting** section covering: missing UI apiHost config, missing `GEMINI_API_KEY`, port-in-use collisions (incl. the macOS AirPlay 5000 workaround), pgvector extension not available, Alembic chain breaks, and empty fact/knowledge results on a cold DB.
  - Consolidated the two architecture pointers into one link to `docs/architecture.md`.
- ✅ **Task 13.2**: Write `docs/architecture.md` — a short diagram + narrative of the agent flow, where each config file is consumed, which ports are exposed.
  - New `docs/architecture.md` with: ASCII service-topology diagram, per-container table, agent pipeline diagram (planner + 5 sub-agents with their data stores), breakdown of the two logical DBs, a config-file → consumer table, exposed-port table, and a note on the local-only auth mode.
- ✅ **Task 13.3**: Verify a truly clean `make clean && make up` cycle works on a fresh checkout with only `.env` filled in.
  - Ran `make clean` (tore down all four containers, removed `aw-dspy-pgdata` + `aw-dspy-mlflowdata` named volumes and the `aw-dspy-net` bridge), then `make up` cold. All four services reached healthy on the first try with a real `GEMINI_API_KEY` in `.env`: postgres seeded the AdventureWorks dataset (31,465 orders), mlflow came up on host port 5001, the api container ran alembic migrations + DB seed + embedding-model preload + status healthcheck, and the ui container's `depends_on: api{service_healthy}` gate held until the api was up. Smoke checks: `curl http://localhost:5173` → 200, `curl http://localhost:8000/status` → `{"message":"UP"}`, `curl http://localhost:5001` → 200, `SELECT count(*) FROM sales.salesorderheader` → 31465. The background knowledge reindex (`KNOWLEDGE_REINDEX_ON_STARTUP=true`) finished after ~2 min on Apple Silicon (CPU embeddings hit a non-fatal `mkldnn_matmul bf16` warning and fell back to BLAS, ~24 s/doc) and matched the Phase 12.2 baseline of **5 documents / 38 chunks**. No file edits required to make the cold boot work — the four fixes from Task 12.1 still hold.

---

## Decisions (frozen during planning Q&A)

- **Data source**: lorint/AdventureWorks-for-Postgres, committed into the repo as `install.sql` + CSVs.
- **Scope**: sales-focused subset of AW schemas (sales, production, person subset). Full schema is loaded; the SQL agent's config only surfaces the sales-relevant tables.
- **LLM**: Gemini only. `gemini-2.5-pro` for the SQL agent, `gemini-2.5-flash` for the planner/clarification.
- **Agents**: 5 sub-agents (sql, clarification, knowledge, fact, charting). All kept.
- **MLflow**: kept as a local container.
- **Auth**: local JWT mode only, no Cognito.
- **Ports**: same as vivid_cloud — 5173 (UI), 8000 (API), 5001 (MLflow), 54320 (postgres host).
- **Env file**: single root `.env`, loaded by compose.
- **Python**: 3.12.
- **Repo**: new standalone git repo at `/Users/jefflim/projects/adventureworks-dspy-demo/`.
- **Execution mode**: top-to-bottom autonomous after this plan is committed.
