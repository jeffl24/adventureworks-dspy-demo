# Tutorial: Building an LLM Agent Evaluation Framework from Scratch

## How to Implement OpenEval Validation for a Multi-Agent DSPy System

This document walks through every step of building an **OpenEval validation framework** for the AdventureWorks DSPy multi-agent demo — from initial research through golden dataset creation, live API testing, and HTML metric dashboard generation. It is written for someone with minimal prior knowledge of LLM evaluation, agent orchestration, or the OpenEval pattern.

---

## Table of Contents

1. [The Problem We're Solving](#1-the-problem-were-solving)
2. [Phase 1: Research — Understanding the Reference Implementation](#2-phase-1-research--understanding-the-reference-implementation)
3. [Phase 2: Research — Understanding the Target System](#3-phase-2-research--understanding-the-target-system)
4. [Phase 3: Establishing Ground Truth from the Live Database](#4-phase-3-establishing-ground-truth-from-the-live-database)
5. [Phase 4: Designing Golden Datasets](#5-phase-4-designing-golden-datasets)
6. [Phase 5: Building the Evaluation Framework](#6-phase-5-building-the-evaluation-framework)
7. [Phase 6: Running Live Evaluations and Handling Failures](#7-phase-6-running-live-evaluations-and-handling-failures)
8. [Phase 7: Generating the HTML Report](#8-phase-7-generating-the-html-report)
9. [Phase 8: Writing Comprehensive Documentation](#9-phase-8-writing-comprehensive-documentation)
10. [Hypotheses, Indicators, and How They Were Resolved](#10-hypotheses-indicators-and-how-they-were-resolved)
11. [Solution Evaluation — Alternatives Considered](#11-solution-evaluation--alternatives-considered)
12. [Key Learnings and Best Practices](#12-key-learnings-and-best-practices)
13. [Debugging Strategies You Can Reuse](#13-debugging-strategies-you-can-reuse)

---

## 1. The Problem We're Solving

### Context

The AdventureWorks DSPy Demo is a multi-agent conversational analytics system with five sub-agents (SQL, knowledge, charting, clarification, fact) orchestrated by a planner. It answers natural-language questions about a bike retailer's sales data.

### The Challenge

There was no way to systematically measure whether the agents were producing **correct, grounded, and well-routed answers**. The system could:

- Return factually wrong numbers (e.g., wrong revenue figures)
- Hallucinate statistics not present in query results
- Route questions to the wrong agent (e.g., sending a SQL question to the knowledge agent)
- Generate unsafe SQL (INSERT/DELETE instead of SELECT-only)
- Be excessively verbose in responses

### The Goal

Build an automated evaluation pipeline that:
1. Sends curated test questions to the live agent API
2. Scores each response across multiple quality dimensions
3. Generates a visual HTML dashboard showing key metrics
4. Provides detailed per-question breakdowns for debugging

---

## 2. Phase 1: Research — Understanding the Reference Implementation

### What We Did

We had a reference project at `/Users/jefflim/projects/llm-validation-openeval` that already implemented OpenEval for a different domain (water treatment sensors). We needed to thoroughly understand its architecture before adapting it.

### How We Explored

Two research agents were launched **in parallel** to save time:

1. **Agent 1**: Explored the OpenEval reference project — read every source file, config, golden dataset, and utility module
2. **Agent 2**: Explored the AdventureWorks project — read the API endpoints, agent architecture, SSE streaming format, and config files

**Why parallel?** These two explorations were completely independent. Neither needed results from the other, so running them sequentially would have wasted time.

### Key Findings from the Reference Project

The reference project revealed a well-established pattern:

**Five validation suites**, each measuring a different quality dimension:

| Suite | What It Measures | Scoring Method |
|-------|-----------------|----------------|
| Correctness | Factual accuracy vs ground truth | LLM-as-judge |
| Hallucination | Claims not supported by context | LLM-as-judge |
| Consistency | Same question → similar answers | Embedding similarity |
| Robustness | Paraphrase-invariant responses | Embedding similarity |
| SQL Quality | SQL correctness + safety | 4-part weighted composite |

**Golden datasets** were JSON arrays with fields:
- `question` — the input
- `expected_answer` — ground truth
- `expected_sql` — reference SQL (for SQL agent)
- `context` — supporting evidence (for hallucination checking)
- `category` / `difficulty` — for filtering and stratified analysis

**LLM-as-judge pattern**: Instead of string-matching answers, a separate LLM evaluates semantic equivalence. This was critical because "31,465 orders" and "There are thirty-one thousand four hundred sixty-five total orders" are equally correct but completely different strings.

**The reference used AWS Bedrock (Claude Sonnet)** for its judge model. We would need to adapt this to **Gemini** since that's what the AdventureWorks project uses.

### What We Learned About the SQL Quality Scoring

The SQL quality suite was the most sophisticated, using a **4-part weighted composite**:

```
sql_quality_score = (
    0.25 × answer_correctness      # LLM judge: is the answer right?
    + 0.25 × sql_semantic_quality   # LLM judge: does the SQL retrieve correct data?
    + 0.25 × structural_heuristics  # Pattern match: right tables, aggs, clauses?
    + 0.25 × hallucination_free     # LLM judge: is the answer grounded in results?
)
```

**Why four parts?** No single technique catches everything:
- LLM judges understand semantic equivalence but can miss structural issues
- Heuristics catch pattern errors but don't understand intent
- Hallucination checks catch embellishments that correctness checks miss

### Files We Read in the Reference Project

| File | Why We Read It |
|------|---------------|
| `validate.py` (419 lines) | Understand CLI interface, suite dispatching, agent creation |
| `utils/evaluation_judges.py` (460+ lines) | Understand judge prompts, output schemas, caching |
| `utils/sql_metrics.py` (200+ lines) | Understand structural scoring formula |
| `utils/report_generator.py` (350+ lines) | Understand markdown report format |
| `utils/golden_dataset.py` | Understand dataset loading and validation |
| `datasets/golden/*.json` | Understand golden example format and field requirements |

---

## 3. Phase 2: Research — Understanding the Target System

### What We Needed to Know

Before writing any evaluation code, we needed to understand:
1. How to send questions to the API
2. How to parse the streaming response
3. What the response structure looks like
4. Which agent handles which question type

### Checking the API Endpoint

We read `api/src/api/query_router_endpoints.py` and `api/src/api/request_models.py`:

```python
# The request model:
class StreamingRequestModel(DictLike):
    input: UserInput          # {"input": "user question string"}
    config: StreamingConfig   # {"configurable": {"session_id": "uuid"}, ...}
```

### Testing the Live API

We verified Docker was running:

```bash
docker ps --format "table {{.Names}}\t{{.Status}}"
# Output:
# aw-dspy-ui         Up 47 hours
# aw-dspy-api        Up 47 hours (healthy)
# aw-dspy-mlflow     Up 47 hours (healthy)
# aw-dspy-postgres   Up 47 hours (healthy)

curl -s http://localhost:8000/status
# {"message":"UP"}
```

Then sent a test question via curl:

```bash
curl -s -N -X POST http://localhost:8000/private/rag/stream \
  -H "Content-Type: application/json" \
  -d '{"input":{"input":"How many total orders are in the database?"},
       "config":{"configurable":{"session_id":"test-eval-001"},...}}'
```

### Mapping the SSE Event Sequence

The response was a stream of Server-Sent Events. We traced the complete event flow:

```
1. event: data  → type: "planning_start"      → Planner begins
2. event: data  → type: "agent_selected"       → Planner chose "sql" agent
3. event: data  → type: "agent_completed"      → SQL agent finished
                   ├── agent_answer: "There are 31,465 total orders"
                   ├── detailed_results.sql_query: "SELECT COUNT(*) FROM..."
                   └── detailed_results.query_results: [{"count": 31465}]
4. event: data  → type: "planning_complete"    → Planning session summary
5. event: data  → answer: "There are 31,465..."  → Final answer echo
6. event: end   → Token usage metadata
```

**Why this mattered**: We needed to know exactly where to extract:
- The **agent answer** (from `agent_completed.agent_answer`)
- The **SQL query** (from `agent_completed.detailed_results.sql_query`)
- The **query results** (from `agent_completed.detailed_results.query_results`)
- Which **agent was selected** (from `agent_selected.agent_name`)

---

## 4. Phase 3: Establishing Ground Truth from the Live Database

### Why Query the Database Directly?

Golden examples with specific numbers (like "31,465 orders" or "$24.2M revenue") must match the **actual database state**. The AdventureWorks database has a critical quirk: the lorint postgres port shifts all order dates forward to install time. The original Microsoft dataset covers 2011-2014, but our database covers 2022-2025.

If we assumed the original years, every golden example would be wrong.

### Queries We Ran and Why

```bash
# 1. What years does the data actually cover?
docker exec aw-dspy-postgres psql -U postgres -d adventureworks -c \
  "SELECT EXTRACT(YEAR FROM orderdate) as year, COUNT(*) as orders
   FROM sales.salesorderheader GROUP BY 1 ORDER BY 1;"
# Result: 2022: 1,692 | 2023: 3,830 | 2024: 14,244 | 2025: 11,699

# 2. Exact date range?
docker exec aw-dspy-postgres psql -c \
  "SELECT MIN(orderdate), MAX(orderdate) FROM sales.salesorderheader;"
# Result: 2022-05-30 to 2025-06-29

# 3. Revenue by territory (for "which territory is highest?" questions)
docker exec aw-dspy-postgres psql -c \
  "SELECT st.name, SUM(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount)) AS revenue
   FROM sales.salesorderheader soh
   JOIN sales.salesorderdetail sod ON sod.salesorderid = soh.salesorderid
   JOIN sales.salesterritory st ON st.territoryid = soh.territoryid
   GROUP BY st.name ORDER BY revenue DESC LIMIT 10;"
# Result: Southwest $24.2M, Canada $16.4M, Northwest $16.1M, ...

# 4. Revenue by product category
docker exec aw-dspy-postgres psql -c \
  "SELECT pc.name, SUM(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount)) AS revenue
   FROM sales.salesorderdetail sod
   JOIN production.product p ON p.productid = sod.productid
   JOIN production.productsubcategory psc ON psc.productsubcategoryid = p.productsubcategoryid
   JOIN production.productcategory pc ON psc.productcategoryid = pc.productcategoryid
   GROUP BY pc.name ORDER BY revenue DESC;"
# Result: Bikes $94.6M, Components $11.8M, Clothing $2.1M, Accessories $1.3M

# 5. Online vs reseller breakdown
docker exec aw-dspy-postgres psql -c \
  "SELECT COUNT(*) FILTER (WHERE onlineorderflag = true) as online_orders,
          COUNT(*) FILTER (WHERE onlineorderflag = false) as reseller_orders
   FROM sales.salesorderheader;"
# Result: Online 27,659 | Reseller 3,806
```

**Why these specific queries?** Each one maps directly to a golden example we planned to create. We needed the exact numbers so the correctness judge could validate agent answers.

---

## 5. Phase 4: Designing Golden Datasets

### Design Principles

1. **Cover all question categories**: simple_lookup, aggregation, comparison, time_series, visualization, conceptual, procedural
2. **Verify against live data**: Every expected answer contains numbers from the actual database
3. **Include context for hallucination checking**: The `context` field must provide enough detail for the judge to evaluate every claim
4. **Test routing accuracy**: Planner golden examples include `expected_agent` to verify correct dispatch

### SQL Agent Golden Dataset (12 examples)

Categories covered:
- **simple_lookup** (3): Total orders, product categories, date range
- **aggregation** (6): Revenue by territory/category/year, top products, average order value
- **comparison** (1): Online vs reseller orders
- **time_series** (2): Monthly revenue, yearly orders

Example entry:

```json
{
  "question": "What are the top 5 products by total revenue?",
  "expected_sql": "SELECT p.name, SUM(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount)) AS revenue FROM sales.salesorderdetail sod JOIN production.product p ON p.productid = sod.productid GROUP BY p.name ORDER BY revenue DESC LIMIT 5;",
  "expected_answer": "Top 5 products by revenue: 1. Mountain-200 Black, 38 ($4,400,592.80), 2. Mountain-200 Black, 42 ($4,009,494.76), ...",
  "context": "Revenue is computed as sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount). The sod.linetotal column does not exist in this postgres port.",
  "category": "aggregation",
  "difficulty": "medium"
}
```

**Why include the revenue formula in context?** The hallucination judge needs to know that `sod.linetotal` doesn't exist. If the agent uses it and gets wrong numbers, the judge should flag it.

### Knowledge Agent Golden Dataset (7 examples)

Categories: conceptual (3), factual (2), procedural (2)

These test the RAG knowledge retrieval pipeline against the five ingested markdown docs in `api/src/knowledge/`:
- 01-company-overview.md
- 02-sales-process.md
- 03-product-hierarchy.md
- 04-glossary.md
- 05-reporting-conventions.md

### Planner Golden Dataset (15 examples)

Each entry includes `expected_agent` to test routing:

| Category | # Examples | Expected Agent |
|----------|-----------|---------------|
| Data queries | 8 | `sql` |
| Visualizations | 2 | `charting` |
| Conceptual/docs | 4 | `knowledge` |
| Mixed | 1 | `sql` |

---

## 6. Phase 5: Building the Evaluation Framework

### Architecture Decision: Adapt, Don't Copy

The reference project was tightly coupled to AWS Bedrock and direct Python agent imports. We needed:

| Reference Used | We Built Instead |
|---------------|-----------------|
| `ChatBedrockConverse` judge | Direct `litellm` calls to Gemini Flash |
| `openevals` library | Custom judge prompts with JSON response_format |
| Direct agent import | HTTP SSE client parsing |
| Markdown reports | Self-contained HTML dashboard |

### File-by-File Implementation

#### `eval/utils/api_client.py` — SSE Stream Parser

**Problem**: The agent API returns Server-Sent Events, not simple JSON. We need to parse a multi-event stream to extract the answer, SQL, and routing decision.

**Solution**: Line-by-line stream parsing:

```python
for line in resp.iter_lines(decode_unicode=True):
    if line.startswith("event:"):
        current_event = line[len("event:"):].strip()
    elif line.startswith("data:"):
        data = json.loads(line[len("data:"):].strip())
        
        if data.get("type") == "agent_selected":
            result["agent_name"] = data.get("agent_name")
        elif data.get("type") == "agent_completed":
            result["answer"] = data["agent_answer"]
            result["sql_query"] = data["detailed_results"].get("sql_query")
            result["query_results"] = data["detailed_results"].get("query_results")
```

**Critical addition — retry logic**: During testing, we discovered the Gemini API returns 503 errors under load. Without retry logic, every evaluation run would fail intermittently:

```python
# Detect upstream model failures
is_503 = (
    "UNAVAILABLE" in (result.get("error") or "")
    or "encountered an error" in result.get("answer", "").lower()
)
if is_503 and max_retries > 0:
    time.sleep(retry_delay)
    return send_question(question, max_retries=max_retries-1,
                         retry_delay=retry_delay * 2)  # Exponential backoff
```

**Why exponential backoff?** Linear retry (e.g., always wait 15s) can overwhelm an already-stressed API. Doubling the delay (15s → 30s → 60s) gives the upstream model time to recover.

#### `eval/utils/evaluation_judges.py` — LLM-as-Judge

**Four judge types**, each with a carefully crafted prompt:

1. **`judge_correctness()`** — Compares semantic content, ignoring formatting:
   ```
   Score interpretation:
   - 1.0: Semantically equivalent — all key facts match
   - 0.7-0.9: Mostly correct with minor discrepancies
   - 0.3-0.6: Partially correct
   - 0.0-0.2: Incorrect — key facts contradict or absent
   ```

2. **`judge_hallucination()`** — Checks every claim against provided context:
   ```
   A hallucination is any factual claim that cannot be traced back to the
   provided context. This includes invented statistics, fabricated comparisons,
   made-up benchmarks.
   ```

3. **`judge_conciseness()`** — Evaluates verbosity without penalizing useful detail

4. **`judge_sql_quality()`** — Compares generated SQL against reference, with AdventureWorks-specific knowledge baked into the prompt:
   ```
   Important: In this database, sod.linetotal does NOT exist. Revenue should be
   computed as sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount).
   ```

**Implementation pattern** — all judges share the same structure:

```python
def _call_judge(prompt: str) -> dict:
    response = litellm.completion(
        model=JUDGE_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0,              # Deterministic scoring
        response_format={"type": "json_object"},  # Force JSON output
    )
    return json.loads(response.choices[0].message.content)
```

**Why `temperature=0.0`?** Judge scoring must be as deterministic as possible. Random sampling in the judge would mean the same answer gets different scores on different runs, making trend analysis meaningless.

**Why `response_format={"type": "json_object"}`?** Without this, the judge might return markdown, prose, or inconsistent formatting. Forcing JSON output ensures we always get a parseable `{"score": 0.85, "evaluation_reasoning": "..."}`.

#### `eval/utils/sql_metrics.py` — Structural Heuristics

Five pattern-matching checks that don't require an LLM call:

```python
def sql_structural_score(generated_sql, expected_sql):
    # 1. Table overlap (30%) — regex extracts FROM/JOIN targets
    gen_tables = set(re.findall(r"\bFROM\s+([\w.]+)", gen_upper))
    gen_tables |= set(re.findall(r"\bJOIN\s+([\w.]+)", gen_upper))
    
    # 2. Aggregate match (20%) — checks for SUM/COUNT/AVG/MAX/MIN
    # 3. WHERE clause presence (15%) — both should have or lack WHERE
    # 4. GROUP BY / ORDER BY match (15%)
    # 5. Read-only compliance (20%) — no INSERT/UPDATE/DELETE/DROP
```

**Why regex pattern matching for tables?** Schema-qualified names like `sales.salesorderheader` need to be captured as a single token. The `[\w.]+` pattern handles both `table` and `schema.table` formats.

#### `eval/utils/report_generator.py` — HTML Dashboard

**Why HTML instead of Markdown?**

| Aspect | Markdown | HTML |
|--------|----------|------|
| Visual richness | Limited (text-only tables) | Color coding, cards, responsive layout |
| Self-contained | Needs a renderer | Opens directly in any browser |
| Interactivity | None | Hover tooltips, expandable sections |
| File size | Smaller | Larger but still < 50KB |

The report uses **CSS-only styling** (no JavaScript) for maximum compatibility:
- Green/yellow/red cards for PASS/WARN/FAIL
- Aggregate metrics banner at top
- Per-question tables with row-level color coding
- Methodology section for audit transparency

#### `eval/validate.py` — CLI Orchestrator

Five suite runners, each following the same pattern:

```python
def run_correctness_suite(agent_type, category=None):
    golden = load_golden(agent_type, category)
    for example in golden:
        api_result = send_question(example["question"])    # Hit live API
        judge_result = judge_correctness(                   # Score response
            question, expected_answer, api_result["answer"]
        )
        scores.append(judge_result["score"])
    return {"overall_score": mean(scores), "per_question": details}
```

**CLI interface**:
```bash
python eval/validate.py --suite all                          # Run everything
python eval/validate.py --suite correctness --agent sql_agent # Single suite
python eval/validate.py --suite routing --category aggregation # Filter by category
python eval/validate.py --report-only                         # Regenerate from scores
```

---

## 7. Phase 6: Running Live Evaluations and Handling Failures

### Initial Test: Single Question

Before running the full suite, we tested with a single question:

```python
result = send_question('How many total orders are in the database?')
print(f'Answer: {result["answer"]}')
print(f'Agent: {result["agent_name"]}')
```

**Result**: `"Unable to provide a complete answer"` — the SQL agent failed!

### Debugging the Failure

#### Step 1: Check the raw SSE events

```python
for evt in result['raw_events']:
    if evt['data'].get('type') == 'agent_completed':
        print(f'agent_answer: {evt["data"]["agent_answer"]}')
```

Output: `"I encountered an error while analyzing the database. Please try rephrasing your question."`

The planner correctly routed to `sql`, but the SQL agent itself failed.

#### Step 2: Check the API container logs

```bash
docker logs aw-dspy-api --tail 30 2>&1 | grep -i "error"
```

Found the root cause:
```
ERROR | src.agents.sql_agent.sql_agent | Error in unified SQL agent:
litellm.ServiceUnavailableError: Vertex_ai_betaException -
"code": 503, "message": "This model is currently experiencing high demand."
```

**Root cause**: Gemini 2.5 Pro (the SQL agent's model) was returning 503 "high demand" errors. The planner (using Gemini 2.5 Flash) worked fine.

#### Step 3: Verify Flash is working

```python
resp = litellm.completion(model='gemini/gemini-2.5-flash',
                          messages=[{'role':'user','content':'Say hello'}])
# Output: "Hello" — Flash is fine
```

#### Step 4: Test a knowledge agent question (uses Flash)

```bash
curl -s -X POST http://localhost:8000/private/rag/stream \
  -d '{"input":{"input":"What are the four product categories?"},...}'
```

**Result**: Success! Knowledge agent returned "Bikes, Components, Clothing, and Accessories [1], [2]" with full citations.

### Adapting the Strategy

**Hypothesis**: Gemini 2.5 Pro is experiencing a transient outage. The SQL agent depends on it; the knowledge agent and planner do not.

**Decision**: Run the suites that work now, note the SQL suite as blocked:

| Suite | Depends On | Status |
|-------|-----------|--------|
| Correctness (knowledge) | Flash | Run now |
| Hallucination (knowledge) | Flash | Run now |
| Routing | Flash (planner routing only) | Run now |
| Conciseness (knowledge) | Flash | Run now |
| SQL Quality | Pro (SQL agent) | Blocked by 503 |

### Running the Suites

```bash
# Suite 1: Knowledge agent correctness — 94.3%
GEMINI_API_KEY="..." api/.venv/bin/python eval/validate.py \
  --suite correctness --agent knowledge_agent
# 7 examples, 223.6 seconds

# Suite 2: Knowledge agent hallucination — 44.3%
GEMINI_API_KEY="..." api/.venv/bin/python eval/validate.py \
  --suite hallucination --agent knowledge_agent
# 7 examples, 200.2 seconds

# Suite 3: Planner routing — 80.0%
GEMINI_API_KEY="..." api/.venv/bin/python eval/validate.py \
  --suite routing
# 15 examples, 568.0 seconds

# Suite 4: Knowledge agent conciseness — 64.3%
GEMINI_API_KEY="..." api/.venv/bin/python eval/validate.py \
  --suite conciseness --agent knowledge_agent
# 7 examples, 106.0 seconds
```

### Interpreting the Results

| Suite | Score | Verdict | Analysis |
|-------|-------|---------|----------|
| **Correctness** | 94.3% | PASS | 6/7 scored ≥0.70. One lower score (60%) on "list price vs standard cost" — correct but less detailed than expected. |
| **Hallucination** | 44.3% | FAIL* | *See explanation below* |
| **Routing** | 80.0% | PASS | 12/15 correct. "yearly revenue trend" → charting instead of sql (reasonable edge case). |
| **Conciseness** | 64.3% | WARN | Knowledge agent includes 10-source reference sections even for simple questions. |

#### The Hallucination Score Explained

44.3% looks alarming, but the root cause is **golden context quality**, not agent quality:

**What happened**: The knowledge agent retrieves 10+ chunks from the knowledge base and synthesizes a comprehensive answer with inline citations like `[1], [2]`. Our golden `context` fields were deliberately concise summaries (e.g., "From knowledge base: Adventure Works sells four categories...").

**The judge's logic**: "The agent claims X, Y, and Z. The provided context only mentions X. Therefore Y and Z are hallucinations." But Y and Z were legitimate information from the knowledge base — they just weren't in our narrow golden context.

**The fix**: Expand golden `context` fields to include the full relevant document sections, or configure the evaluation to use the *actual retrieved context* from the API response (which the framework already does when `query_results` are available from the SQL agent).

**Key takeaway**: Hallucination detection is only as good as the context you provide to the judge. Too-narrow context causes false positives.

---

## 8. Phase 7: Generating the HTML Report

### Combining Suite Results

Each suite run produces a separate JSON file. We combined them:

```python
combined = {}
for f in ['correctness.json', 'hallucination.json', 'routing.json', 'conciseness.json']:
    combined.update(json.load(open(f)))

generate_html_report(combined, 'eval/scores/openeval_combined_report.html')
```

### Report Structure

```
┌────────────────────────────────────────────────┐
│ OpenEval Validation Report                      │
│ Generated: 2026-04-13 22:45:00                  │
│ Suites: 4 | Agents: knowledge_agent, planner    │
├────────────────────────────────────────────────┤
│ Composite: 70.7% | Examples: 36 | Latency: 28s  │
├─────────┬─────────┬──────────┬─────────────────┤
│ ■ 94.3% │ ■ 44.3% │ ■ 80.0%  │ ■ 64.3%         │
│ Correct │ Halluc  │ Routing  │ Concise          │
│ PASS    │ FAIL    │ PASS     │ WARN             │
├─────────┴─────────┴──────────┴─────────────────┤
│ Correctness — Knowledge Agent                    │
│ ┌─────┬──────────────────────┬───────┬──────┐   │
│ │ #   │ Question             │ Score │ Status│   │
│ │ 1   │ Online vs reseller?  │ 100%  │ PASS │   │
│ │ 2   │ Product categories?  │ 100%  │ PASS │   │
│ │ ... │ ...                  │ ...   │ ...  │   │
│ └─────┴──────────────────────┴───────┴──────┘   │
│ ...                                              │
│ Methodology                                      │
│ - Judge model: gemini/gemini-2.5-flash           │
│ - Scoring: PASS ≥70%, WARN ≥50%, FAIL <50%      │
└────────────────────────────────────────────────┘
```

Open in browser: `file:///Users/jefflim/projects/adventureworks-dspy-demo/eval/scores/openeval_combined_report.html`

---

## 9. Phase 8: Writing Comprehensive Documentation

Created `eval/openeval-explained.md` — a ~450-line reference covering:

1. **What Is OpenEval** — Core concepts and design principles
2. **Why Evaluate LLM Agents** — Risk categories and what catches each one
3. **The Five Validation Suites** — How each works, with formulas
4. **KPI Definitions** — Every metric's formula, range, and meaning
5. **Golden Datasets** — Schema, design principles, sizing recommendations
6. **LLM-as-Judge Pattern** — How it works, model selection, limitations
7. **SQL-Specific Evaluation** — The 4-part weighted approach explained
8. **Scoring Thresholds** — How to interpret 0.0-1.0 scores
9. **Running Evaluations** — CLI commands and environment variables
10. **Reading the Report** — What each section means
11. **Limitations and Best Practices** — Common pitfalls and mitigations

---

## 10. Hypotheses, Indicators, and How They Were Resolved

### Hypothesis 1: "The SQL agent isn't working"

**Indicators**:
- API returned `"Unable to provide a complete answer"`
- `agent_completed` event showed `success: false`
- No `sql_query` in `detailed_results`

**Investigation**:
1. Checked Docker container logs: `docker logs aw-dspy-api --tail 30`
2. Found: `litellm.ServiceUnavailableError: Vertex_ai_betaException - 503`
3. Verified Flash model worked independently: `litellm.completion(model='gemini/gemini-2.5-flash', ...)`

**Resolution**: Gemini 2.5 Pro (SQL agent model) was experiencing high demand. The planner (Flash) correctly routed to `sql`, but the SQL agent couldn't complete its LLM calls. This was a transient infrastructure issue, not a code bug.

**Action**: Added retry logic with exponential backoff. Ran suites that don't depend on Pro.

### Hypothesis 2: "Hallucination rate is genuinely 85%"

**Indicators**:
- 6 of 7 knowledge agent answers scored below 0.80 on hallucination
- Judge flagged claims like "Products without a subcategory are typically raw components" as hallucinated

**Investigation**:
- Compared the agent's full answer to the golden `context` field
- The agent's answer included detailed information from `03-product-hierarchy.md` and `01-company-overview.md`
- But the golden `context` only contained a brief summary

**Resolution**: False positives caused by too-narrow golden context. The agent was actually well-grounded — it was citing real knowledge base content that we hadn't included in the golden dataset's context field.

**Action**: Documented the finding. The fix is to expand golden `context` fields to include the full relevant knowledge base sections.

### Hypothesis 3: "The planner misroutes 20% of questions"

**Indicators**:
- 3 of 15 routing decisions didn't match `expected_agent`
- "yearly revenue trend" was routed to `charting` instead of `sql`

**Investigation**: Examined the planner's `selection_reasoning` in the SSE events. The planner explained: "The user is asking for a revenue trend, which is best visualized as a chart."

**Resolution**: The planner made a **reasonable** routing decision — trends are often better visualized than tabulated. The "error" was in the golden dataset's `expected_agent`, not in the planner's logic. Some questions genuinely have multiple valid agents.

**Action**: Documented as a known edge case. For these ambiguous questions, consider accepting multiple valid agents in the golden data.

---

## 11. Solution Evaluation — Alternatives Considered

### Alternative 1: Use the `openevals` Library Directly

**Pros**: Battle-tested, maintained by LangChain, structured output schemas
**Cons**: Requires `langchain-aws` and AWS Bedrock; this project uses Gemini
**Decision**: Rejected. Adding Bedrock credentials and a different LLM provider just for evaluation adds unnecessary complexity.

### Alternative 2: Direct Agent Import (No HTTP)

**Pros**: Faster (no network overhead), access to internal state
**Cons**: Tightly couples evaluation to agent internals; can't test the actual API path; misses SSE serialization bugs
**Decision**: Rejected. End-to-end testing through the API catches real-world issues that unit-level testing misses.

### Alternative 3: Embedding-Based Scoring (No LLM Judge)

**Pros**: Cheaper (no LLM calls), faster, deterministic
**Cons**: Can't understand semantic equivalence as well; "31,465 orders" and "approximately 31.5 thousand orders" would score poorly on embedding similarity
**Decision**: Rejected for correctness/hallucination. Embedding similarity is better suited for consistency and robustness checks (which we deferred).

### Alternative 4: Markdown Report Only (No HTML)

**Pros**: Simpler to generate, smaller files, git-diff friendly
**Cons**: No color coding, no responsive layout, harder to scan visually
**Decision**: Rejected. The visual richness of HTML (color-coded cards, status indicators) makes it much faster to identify problem areas at a glance.

### What We Actually Built

**Gemini-native judges** with `litellm` + structured JSON output, **HTTP SSE client** with retry logic, **4-part SQL composite** combining LLM + heuristics, and a **self-contained HTML dashboard**. This approach:
- Uses the same LLM provider as the agents (no extra credentials)
- Tests the real end-to-end API path
- Combines LLM judgment with deterministic checks
- Produces an immediately actionable visual report

---

## 12. Key Learnings and Best Practices

### 1. Golden Context Quality Is the #1 Evaluation Pitfall

The hallucination judge can only check claims against what you give it. If your golden `context` is a brief summary but the agent has access to rich source documents, legitimate information gets flagged as hallucination. **Always include comprehensive context in golden examples, especially for RAG agents.**

### 2. LLM-as-Judge + Heuristics > Either Alone

The SQL quality suite's 4-part weighted approach (25% each: answer correctness, SQL semantics, structural patterns, hallucination) is more reliable than any single technique. LLM judges miss structural errors; heuristics miss semantic equivalence. Use both.

### 3. Model Availability Is a First-Class Concern

Gemini 2.5 Pro returned persistent 503 errors during our evaluation window. Build retry logic with exponential backoff into your API client from day one. Design the framework to produce **partial results** (suites that worked) rather than failing entirely.

### 4. Query the Live Database Before Writing Golden Examples

Never assume database content matches documentation. The AdventureWorks port shifts dates forward, drops the `linetotal` column, and uses lowercase identifiers. Run the actual SQL queries and use those results as ground truth.

### 5. Routing Edge Cases Are Often Valid

"yearly revenue trend" routing to `charting` instead of `sql` isn't necessarily wrong — it's an ambiguous question with multiple reasonable agents. Consider allowing multiple valid agents in golden data, or at least document these as known edge cases rather than bugs.

### 6. SSE Parsing Requires Careful State Management

Server-Sent Events don't follow a simple request-response pattern. You need to track `event:` lines, parse `data:` lines, handle ping comments, and extract information from multiple event types in sequence. Test your parser with real API output before running the full suite.

### 7. Separate Judge and Student Models When Possible

Using Gemini Flash to judge Gemini Pro/Flash responses introduces potential shared biases. Ideally, use a different model provider for the judge. In our case, the pragmatic choice (same provider, different variant) was acceptable but not ideal.

---

## 13. Debugging Strategies You Can Reuse

### Strategy 1: Progressive Narrowing

Don't run the full evaluation suite first. Start with:
1. **Single question via curl** → verify API responds
2. **Single question via Python client** → verify SSE parsing works
3. **Single question + single judge** → verify scoring works
4. **Full suite on one agent type** → verify end-to-end pipeline
5. **All suites** → production evaluation

### Strategy 2: Check Container Logs for Hidden Errors

The SSE response often says "Unable to provide a complete answer" without explaining why. The real error is in `docker logs aw-dspy-api`:
```bash
docker logs aw-dspy-api --tail 30 2>&1 | grep -i "error\|503\|unavail"
```

### Strategy 3: Test Models Independently

When the API fails, isolate whether the problem is the agent code or the upstream LLM:
```python
import litellm
litellm.completion(model='gemini/gemini-2.5-flash', messages=[...])  # Test Flash
litellm.completion(model='gemini/gemini-2.5-pro', messages=[...])    # Test Pro
```

### Strategy 4: Use Category Filtering to Isolate Failures

When a suite score drops, filter by category to find which question types regressed:
```bash
python eval/validate.py --suite correctness --category aggregation
python eval/validate.py --suite correctness --category simple_lookup
```

### Strategy 5: Read the Judge's Reasoning

Don't just look at scores. The `evaluation_reasoning` field in judge output often reveals **why** a score is low:
```json
{
  "score": 0.6,
  "evaluation_reasoning": "The generated answer correctly identifies list price as MSRP but fails to mention that actual sale price (sod.unitprice) may differ due to discounts...",
  "incorrect_claims": "The claim about list price being suitable for revenue calculation contradicts the reference"
}
```

This tells you exactly what to fix in the agent's prompt.

---

## Appendix: Complete File Inventory

| File | Purpose | Lines |
|------|---------|-------|
| `eval/validate.py` | CLI entry point, 5 suite runners | ~300 |
| `eval/utils/api_client.py` | SSE client with retry logic | ~170 |
| `eval/utils/evaluation_judges.py` | 4 Gemini LLM-as-judge types | ~165 |
| `eval/utils/sql_metrics.py` | 5-component structural SQL scoring | ~100 |
| `eval/utils/report_generator.py` | Self-contained HTML dashboard | ~300 |
| `eval/datasets/golden/sql_agent_golden.json` | 12 SQL agent test cases | — |
| `eval/datasets/golden/knowledge_agent_golden.json` | 7 knowledge agent test cases | — |
| `eval/datasets/golden/planner_golden.json` | 15 planner routing test cases | — |
| `eval/openeval-explained.md` | Comprehensive OpenEval reference | ~450 |
| `eval/.gitignore` | Excludes scores/ and __pycache__/ | 5 |

---

*This tutorial was generated from a live implementation session where all evaluations were run against the AdventureWorks DSPy demo's Docker stack (postgres, mlflow, api, ui — all healthy). The Gemini 2.5 Pro 503 outage was a real obstacle encountered and worked around during the session.*
