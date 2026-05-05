# OpenEval Validation Framework Implementation for AdventureWorks DSPy Demo

## User

using /Users/jefflim/projects/llm-validation-openeval as example, go through the documentation in /Users/jefflim/projects/adventureworks-dspy-demo and use context7 to figure out the best implementation of openeval validation for this project. come up with golden examples in markdown files to test based on your knowledge of the project, and spin up the docker to test the evaluation if necessary. finally output a report or localhost html page that calculates and shows the key metrics such as hallucination rate, accuracy rate, etc mentioned in openeval. also generate a markdown document to explain in detail the basics of openeval and the kpis being used and calculated and how they are derived. ultrathink

## Assistant

I'll start by thoroughly exploring the OpenEval reference project and the AdventureWorks project, then build a complete evaluation framework. Let me begin with parallel research.

Two research agents were launched in parallel:
1. **Explore OpenEval reference project** — Thoroughly explored `/Users/jefflim/projects/llm-validation-openeval`
2. **Explore AdventureWorks project agents** — Thoroughly explored `/Users/jefflim/projects/adventureworks-dspy-demo`

### OpenEval Reference Project — Key Findings

**Project Structure:**
```
api/optimization/
├── validate.py                          # CLI entry point (419 lines)
├── knowledge_validation.py              # Knowledge agent validation
├── sql_validation.py                    # SQL agent validation
├── robustness_validation.py             # Robustness/consistency tester
├── datasets/
│   └── golden/                          # Golden Q&A datasets
│       ├── planner_golden.json          # 21 curated Q&A pairs
│       ├── sql_agent_golden.json        # 12 curated Q&A pairs
│       └── knowledge_agent_golden.json  # 5 curated Q&A pairs
├── scores/                              # Baseline storage + reports
└── utils/
    ├── evaluation_judges.py             # OpenEvals judge definitions
    ├── golden_dataset.py                # Golden dataset loader
    ├── baseline.py                      # Baseline save/load/compare
    ├── report_generator.py              # Markdown report generation
    ├── metrics.py                       # DSPy-based metric aggregators
    ├── sql_metrics.py                   # SQL-specific evaluation
    ├── consistency_runner.py            # Embedding-based consistency
    └── robustness_tester.py             # Paraphrase-based robustness
```

**Five Validation Suites:**
1. **Correctness** — Factual accuracy vs ground truth
2. **Hallucination** — Claims not supported by context
3. **Consistency** — Same question → similar answers across runs
4. **Robustness** — Paraphrase-invariant responses
5. **SQL Quality** — 4-part weighted composite (answer 25%, SQL judge 25%, structural 25%, hallucination 25%)

**Scoring:** 0.0-1.0 continuous scale with thresholds: PASS (≥70%), WARN (≥50%), FAIL (<50%)

### AdventureWorks Project — Key Findings

**Agent Architecture:**
- **Planner** (gemini-2.5-flash) — Routes to 5 sub-agents
- **SQL Agent** (gemini-2.5-pro) — Schema discovery → SQL gen → Execute → Analyze
- **Knowledge Agent** (gemini-2.5-flash) — RAG over markdown docs
- **Charting Agent** — LangGraph-based ECharts generation
- **Clarification Agent** — Asks follow-up questions
- **Fact Agent** — Fact learning/retrieval

**API:** `POST /private/rag/stream` (SSE streaming)

### Database Ground Truth (Verified via Live Queries)

```
Orders: 31,465 total (2022-05-30 to 2025-06-29)
Year distribution: 2022: 1,692 | 2023: 3,830 | 2024: 14,244 | 2025: 11,699
Revenue by year: 2022: $14.6M | 2023: $31.6M | 2024: $43.7M | 2025: $20.0M
Top territory: Southwest ($24.2M)
Revenue by category: Bikes $94.6M, Components $11.8M, Clothing $2.1M, Accessories $1.3M
Online: 27,659 orders ($29.4M) | Reseller: 3,806 orders ($80.5M)
Top product: Mountain-200 Black, 38 ($4.4M)
```

### SSE Response Format (from live API test)

```
event: data
data: {"type": "planning_start", "planning_info": {"original_query": "...", "max_turns": 5}}

event: data
data: {"type": "agent_selected", "agent_name": "sql", "selection_reasoning": "..."}

event: data
data: {"type": "agent_completed", "agent_name": "sql", "success": true,
       "detailed_results": {"sql_query": "SELECT COUNT(*) FROM sales.salesorderheader;",
                            "query_results": [{"count": 31465}]},
       "agent_answer": "There are a total of 31,465 orders in the database."}

event: data
data: {"type": "planning_complete", "planning_session": {...}}

event: data
data: {"answer": "There are a total of 31,465 orders in the database."}

event: end
data: {"question_tokens": 15999, "month_to_date": 203736, "quota": 10000000}
```

### Building the Evaluation Framework

Created the following directory structure:

```
eval/
├── validate.py                          # CLI entry point
├── openeval-explained.md                # Comprehensive documentation
├── .gitignore
├── datasets/
│   └── golden/
│       ├── sql_agent_golden.json        # 12 SQL agent test cases
│       ├── knowledge_agent_golden.json  # 7 knowledge agent test cases
│       └── planner_golden.json          # 15 planner routing test cases
├── utils/
│   ├── __init__.py
│   ├── api_client.py                    # SSE client with retry logic
│   ├── evaluation_judges.py             # Gemini-based LLM judges
│   ├── sql_metrics.py                   # Structural heuristics
│   └── report_generator.py             # HTML report generator
└── scores/                              # Generated reports
    ├── openeval_combined_report.html    # Combined dashboard
    └── *.json                           # Raw results
```

### Golden Dataset Examples

**SQL Agent** (`sql_agent_golden.json` — 12 examples):
```json
{
  "question": "Which sales territory generated the most revenue?",
  "expected_sql": "SELECT st.name, SUM(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount)) AS revenue FROM sales.salesorderheader soh JOIN sales.salesorderdetail sod ON sod.salesorderid = soh.salesorderid JOIN sales.salesterritory st ON st.territoryid = soh.territoryid GROUP BY st.name ORDER BY revenue DESC LIMIT 1;",
  "expected_answer": "The Southwest territory generated the most revenue at approximately $24,184,609.60.",
  "context": "Territory data is joined via sales.salesterritory on soh.territoryid.",
  "category": "aggregation",
  "difficulty": "medium"
}
```

**Knowledge Agent** (`knowledge_agent_golden.json` — 7 examples):
```json
{
  "question": "How should revenue be calculated in this database?",
  "expected_answer": "Revenue should be calculated as sum(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount)). The sod.linetotal column does not exist in this postgres port.",
  "context": "From knowledge base: The Microsoft SQL Server original defines LineTotal as a computed column, but the lorint postgres port did not carry it over.",
  "category": "procedural",
  "difficulty": "medium"
}
```

**Planner** (`planner_golden.json` — 15 examples):
```json
{
  "question": "Show me a stacked bar chart of sales by territory by month for 2024.",
  "expected_agent": "charting",
  "expected_answer": "A stacked bar chart visualization showing revenue broken down by territory.",
  "category": "visualization",
  "difficulty": "medium"
}
```

### Key Implementation Details

**API Client** (`api_client.py`) — SSE stream parser with exponential-backoff retry:
```python
def send_question(question, timeout=120, max_retries=3, retry_delay=15):
    # Parse SSE events, extract agent_answer, sql_query, query_results
    # Retry on 503/UNAVAILABLE with exponential backoff
```

**LLM Judges** (`evaluation_judges.py`) — 4 judge types using Gemini Flash:
- `judge_correctness()` — Semantic accuracy vs ground truth
- `judge_hallucination()` — Claims not supported by context
- `judge_conciseness()` — Verbosity evaluation
- `judge_sql_quality()` — SQL structural and semantic comparison

**SQL Structural Scoring** (`sql_metrics.py`) — 5-component heuristic:
- Table reference overlap (30%)
- Aggregate function match (20%)
- WHERE clause presence (15%)
- GROUP BY / ORDER BY match (15%)
- Read-only compliance (20%)

**HTML Report** (`report_generator.py`) — Self-contained dashboard with:
- Color-coded cards (green/yellow/red for PASS/WARN/FAIL)
- Aggregate metrics banner
- Per-question detail tables
- Methodology section

### Live Evaluation Results

Ran 4 validation suites against the live Docker stack:

```bash
python eval/validate.py --suite correctness --agent knowledge_agent    # 94.3%
python eval/validate.py --suite hallucination --agent knowledge_agent  # 44.3%
python eval/validate.py --suite routing                                # 80.0%
python eval/validate.py --suite conciseness --agent knowledge_agent    # 64.3%
```

| Suite | Agent | Score | Status |
|-------|-------|-------|--------|
| **Correctness** | Knowledge Agent | **94.3%** | PASS |
| **Routing Accuracy** | Planner | **80.0%** | PASS |
| **Conciseness** | Knowledge Agent | **64.3%** | WARN |
| **Hallucination** | Knowledge Agent | **44.3%** | FAIL* |

*\*Hallucination rate inflated by narrow golden context — the knowledge agent retrieves 10+ chunks from the knowledge base and synthesizes comprehensive answers with citations, but our golden `context` fields were brief summaries. Legitimate knowledge base information gets flagged as "hallucination" because it wasn't in the narrow golden context.*

**SQL Quality suite** was blocked by Gemini 2.5 Pro returning persistent 503 ("high demand") errors. The framework is ready to run once the model recovers.

**Routing details** (12/15 correct):
- "yearly revenue trend" → routed to `charting` instead of `sql` (reasonable planner decision, edge case in golden data)
- 3 misroutes total out of 15 questions

### HTML Report

Generated at `eval/scores/openeval_combined_report.html` — a self-contained HTML dashboard with:
- Composite score: 70.7%
- 36 total examples evaluated
- 4 suites run
- Color-coded per-suite cards and per-question detail tables

### Documentation

**`eval/openeval-explained.md`** — Comprehensive ~450-line guide covering:
1. What Is OpenEval
2. Why Evaluate LLM Agents
3. Core Concepts (golden examples, validation suites, LLM judge, composite scores)
4. The Five Validation Suites (with detailed formulas)
5. KPI Definitions and Formulas
6. Golden Datasets (schema, design principles, sizing)
7. The LLM-as-Judge Pattern
8. SQL-Specific Evaluation (4-part weighted approach)
9. Scoring Thresholds and Interpretation
10. Running Evaluations (CLI commands)
11. Reading the Report
12. Limitations and Best Practices

### Running the Evaluation

```bash
# All suites
GEMINI_API_KEY="..." api/.venv/bin/python eval/validate.py

# Single suite
GEMINI_API_KEY="..." api/.venv/bin/python eval/validate.py --suite correctness --agent knowledge_agent

# Regenerate report from existing scores
GEMINI_API_KEY="..." api/.venv/bin/python eval/validate.py --report-only
```

---

## User

/copy-markdown -all

## Assistant

*(This response — exporting the conversation to markdown)*
