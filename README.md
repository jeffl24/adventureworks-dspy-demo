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

## Example Prompts

- "What were total sales by month in 2013?"
- "Show me a stacked bar chart of sales by territory by month for Q4 2013."
- "Which sales territory had the highest revenue last year?"
- "Top 10 products by units sold in 2013."
- "Which customers have placed the most orders?"

## Architecture

See [PLAN.md](./PLAN.md) for the full implementation plan and [docs/architecture.md](./docs/architecture.md) once generated.

## Commands

Run `make help` for the full list.
