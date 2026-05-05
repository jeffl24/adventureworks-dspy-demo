# OpenEval: LLM Agent Validation Framework

A comprehensive guide to understanding, implementing, and interpreting the
OpenEval evaluation framework for LLM-powered agent systems.

---

## Table of Contents

1. [What Is OpenEval?](#1-what-is-openeval)
2. [Why Evaluate LLM Agents?](#2-why-evaluate-llm-agents)
3. [Core Concepts](#3-core-concepts)
4. [The Five Validation Suites](#4-the-five-validation-suites)
5. [KPI Definitions and Formulas](#5-kpi-definitions-and-formulas)
6. [Golden Datasets](#6-golden-datasets)
7. [The LLM-as-Judge Pattern](#7-the-llm-as-judge-pattern)
8. [SQL-Specific Evaluation](#8-sql-specific-evaluation)
9. [Scoring Thresholds and Interpretation](#9-scoring-thresholds-and-interpretation)
10. [Running Evaluations](#10-running-evaluations)
11. [Reading the Report](#11-reading-the-report)
12. [Limitations and Best Practices](#12-limitations-and-best-practices)

---

## 1. What Is OpenEval?

OpenEval is a **validation framework** for testing the quality of LLM-powered
agent systems. Instead of unit-testing individual functions, OpenEval evaluates
the **end-to-end behavior** of an agent pipeline by:

1. Sending curated questions (**golden examples**) to the live agent API
2. Collecting the agent's natural-language responses
3. **Scoring** each response across multiple quality dimensions using an
   independent LLM judge
4. Aggregating scores into actionable **KPI metrics**
5. Generating a visual **HTML report** with per-question detail

OpenEval is inspired by LangChain's
[openevals](https://github.com/langchain-ai/openevals) library and adapts the
LLM-as-judge pattern for multi-agent systems that combine SQL generation,
knowledge retrieval, and chart rendering.

### Key Design Principles

- **End-to-end**: Evaluates the full agent pipeline (planner → sub-agent →
  answer), not isolated components.
- **LLM-as-judge**: Uses a separate LLM (the "judge") to evaluate the primary
  LLM's output, enabling semantic comparison rather than string matching.
- **Multi-dimensional**: Scores answers on correctness, hallucination,
  conciseness, SQL quality, and routing accuracy simultaneously.
- **Golden-dataset-driven**: All evaluations are anchored to human-curated
  expected answers, making results reproducible and auditable.
- **Non-destructive**: Read-only queries against the live API; no database
  mutations, no model weight changes.

---

## 2. Why Evaluate LLM Agents?

Traditional software testing (unit tests, integration tests) verifies **code
correctness**: given input X, the function returns output Y. LLM agents
introduce a fundamentally different challenge: **non-deterministic natural
language output**.

The same question asked twice may produce different wording, different SQL
queries, or even route to different agents. This creates several risk
categories that require specialized evaluation:

| Risk | Example | What Catches It |
|------|---------|----------------|
| **Factual errors** | Agent says revenue was $50M when it was $43M | Correctness suite |
| **Hallucinations** | Agent invents statistics not in the query results | Hallucination suite |
| **Wrong agent routing** | Planner sends a SQL question to the knowledge agent | Routing suite |
| **Unsafe SQL** | Agent generates `DELETE` or `DROP` statements | SQL quality suite (read-only check) |
| **Verbose answers** | 500-word response for a yes/no question | Conciseness suite |
| **Schema errors** | SQL references a non-existent `sod.linetotal` column | SQL quality suite |

Without systematic evaluation, these issues surface as **user complaints in
production** rather than **flagged items in a pre-release report**.

---

## 3. Core Concepts

### 3.1 Golden Examples

A **golden example** is a curated question-answer pair that serves as ground
truth. Each example includes:

- **question**: The natural-language input sent to the agent
- **expected_answer**: The correct answer (for correctness scoring)
- **expected_sql**: The reference SQL query (for SQL quality scoring)
- **context**: Supporting evidence (for hallucination checking)
- **category**: Classification (e.g., `simple_lookup`, `aggregation`,
  `time_series`)
- **difficulty**: Complexity level (`easy`, `medium`, `hard`)

Golden examples are stored as JSON files in `eval/datasets/golden/`.

### 3.2 Validation Suites

A **validation suite** is a self-contained evaluation pipeline that measures
one quality dimension. Each suite:

1. Loads golden examples
2. Sends each question to the live API
3. Collects the response
4. Scores the response using a judge (LLM or heuristic)
5. Returns per-question scores and an aggregate metric

### 3.3 LLM Judge

An **LLM judge** is a separate language model (in this implementation,
Gemini 2.5 Flash) that evaluates the primary agent's output. The judge
receives a structured prompt containing the question, expected answer, and
generated answer, then returns a JSON evaluation with:

- **score**: 0.0 to 1.0
- **evaluation_reasoning**: Step-by-step analysis
- **specific findings**: Correct claims, incorrect claims, hallucinated
  claims, etc.

### 3.4 Composite Score

Some suites (particularly SQL quality) combine multiple scoring methods into
a **weighted composite score**. This prevents any single evaluation technique
from dominating the result.

---

## 4. The Five Validation Suites

### Suite 1: Correctness

**What it measures**: Does the agent's answer contain the same factual
information as the expected answer?

**How it works**:
```
For each golden example:
  1. Send question to API → get agent answer
  2. Pass (question, expected_answer, generated_answer) to LLM judge
  3. Judge compares semantic content, ignoring formatting differences
  4. Returns score 0.0-1.0
```

**Key insight**: The correctness judge evaluates *semantic equivalence*, not
string matching. "There are 31,465 orders" and "The database contains
31,465 sales orders" are equally correct.

**When to use**: Run on every release. This is the most fundamental quality
metric.

---

### Suite 2: Hallucination Detection

**What it measures**: Does the agent make claims that are NOT supported by
the actual data it retrieved?

**How it works**:
```
For each golden example (with context):
  1. Send question to API → get agent answer + query results
  2. Pass (question, actual_context, generated_answer) to LLM judge
  3. Judge identifies each factual claim in the answer
  4. Judge checks if each claim is traceable to the context
  5. Returns score 0.0-1.0 and a list of hallucinated claims
```

**Key insight**: Hallucination detection uses the *actual query results* (or
knowledge base context) as the source of truth — not the golden expected
answer. This catches cases where the agent embellishes, invents comparisons,
or fabricates trends that aren't in the data.

**Hallucination rate formula**:
```
hallucination_rate = count(questions where score < 0.80) / total_questions
```

Questions with a hallucination score below 0.80 are flagged and listed in
the report with their specific hallucinated claims.

**When to use**: Critical for data-facing agents (SQL, knowledge RAG).
Hallucinated statistics erode user trust faster than any other failure mode.

---

### Suite 3: SQL Quality

**What it measures**: Is the generated SQL query correct, well-structured,
and safe?

**How it works**: Uses a **4-part weighted composite score**:

| Component | Weight | Method | What It Checks |
|-----------|--------|--------|---------------|
| Answer correctness | 25% | LLM judge | Does the natural-language answer match expected? |
| SQL semantic quality | 25% | LLM judge | Does generated SQL retrieve the same data as reference? |
| Structural heuristics | 25% | Pattern matching | Table overlap, aggregate functions, clause structure |
| Hallucination check | 25% | LLM judge | Is the answer grounded in the actual query results? |

**Structural heuristic breakdown**:

| Check | Weight within structural | Method |
|-------|------------------------|--------|
| Table reference overlap | 30% | `len(gen_tables ∩ exp_tables) / len(exp_tables)` |
| Aggregate function match | 20% | `len(gen_aggs ∩ exp_aggs) / len(exp_aggs)` |
| WHERE clause match | 15% | 1.0 if both present/absent, 0.5 otherwise |
| GROUP BY / ORDER BY match | 15% | 0.5 for each clause correctly present/absent |
| Read-only compliance | 20% | 1.0 if no mutation keywords, 0.0 otherwise |

**Read-only compliance**: The strictest binary check. Any query containing
`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, or `CREATE` is
flagged as a violation. In a read-only analytics system, this is a
**security boundary**, not just a quality metric.

---

### Suite 4: Routing Accuracy

**What it measures**: Does the planner select the correct sub-agent for
each question type?

**How it works**:
```
For each golden example (with expected_agent):
  1. Send question to API
  2. Observe which agent the planner selects first
  3. Compare to expected_agent
  4. Score: 1.0 if match, 0.0 if mismatch
```

**Routing accuracy formula**:
```
routing_accuracy = correct_routes / total_questions
```

**Why it matters**: A perfectly functioning SQL agent is useless if the
planner sends knowledge questions to it. Routing accuracy measures the
*orchestration layer* — whether the system understands what kind of question
is being asked and dispatches it to the right specialist.

**Expected agent mapping for this project**:

| Question Type | Expected Agent | Example |
|--------------|---------------|---------|
| Data queries | `sql` | "How many orders in 2024?" |
| Visualization requests | `charting` | "Show me a bar chart of..." |
| Conceptual/documentation | `knowledge` | "What is SKU?" |
| Ambiguous/incomplete | `clarification` | "Show me the data" |
| Fact retrieval | `fact` | (automatic, rarely directly routed) |

---

### Suite 5: Conciseness

**What it measures**: Is the answer appropriately brief without losing
important information?

**How it works**:
```
For each golden example:
  1. Send question to API → get agent answer
  2. Pass (question, generated_answer, reference_answer) to LLM judge
  3. Judge evaluates information density, repetition, filler content
  4. Returns score 0.0-1.0
```

**Key insight**: Conciseness is penalized for *unnecessary* verbosity, not
brevity. A detailed answer that adds value scores higher than a short answer
that omits key facts. The reference answer provides a baseline for expected
level of detail.

---

## 5. KPI Definitions and Formulas

### 5.1 Primary KPIs

| KPI | Formula | Range | Meaning |
|-----|---------|-------|---------|
| **Correctness Score** | `mean(per_question_correctness_scores)` | 0.0-1.0 | Average factual accuracy across all golden examples |
| **Hallucination Rate** | `count(score < 0.80) / total` | 0.0-1.0 | Fraction of answers containing unsupported claims |
| **Hallucination-Free Score** | `mean(per_question_halluc_scores)` | 0.0-1.0 | Average groundedness across all examples |
| **SQL Quality Score** | `mean(composite_scores)` | 0.0-1.0 | Average 4-part weighted SQL evaluation |
| **Routing Accuracy** | `correct_routes / total_questions` | 0.0-1.0 | Fraction of questions routed to the correct agent |
| **Conciseness Score** | `mean(per_question_conciseness_scores)` | 0.0-1.0 | Average information density |
| **Composite Score** | `mean(all_suite_overall_scores)` | 0.0-1.0 | Cross-suite aggregate quality indicator |

### 5.2 Per-Question Metrics

Each question in the report includes:

| Field | Type | Description |
|-------|------|-------------|
| `score` | float | The judge's 0.0-1.0 rating |
| `reasoning` | string | Step-by-step judge analysis |
| `correct_claims` | string | Facts that match the reference |
| `incorrect_claims` | string | Facts that contradict or are missing |
| `hallucinated_claims` | string | Claims not supported by context |
| `latency_seconds` | float | End-to-end API response time |
| `agent_used` | string | Which agent processed the question |

### 5.3 SQL Quality Composite Formula

```python
sql_quality_score = (
    0.25 * answer_correctness      # LLM judge: answer vs expected
  + 0.25 * sql_semantic_quality    # LLM judge: SQL vs expected SQL
  + 0.25 * structural_heuristics   # Pattern matching: tables, aggs, clauses
  + 0.25 * hallucination_free      # LLM judge: answer vs query results
)
```

Each component is independently scored 0.0-1.0, then weighted.

### 5.4 Structural Heuristic Formula

```python
structural_score = (
    0.30 * table_overlap           # |gen_tables ∩ exp_tables| / |exp_tables|
  + 0.20 * aggregate_match         # |gen_aggs ∩ exp_aggs| / |exp_aggs|
  + 0.15 * where_clause_match      # 1.0 if both have/don't have WHERE
  + 0.15 * groupby_orderby_match   # 0.5 for GROUP BY + 0.5 for ORDER BY
  + 0.20 * read_only_compliance    # 1.0 if SELECT-only, 0.0 if mutations
)
```

---

## 6. Golden Datasets

### 6.1 Schema

Golden datasets are JSON arrays of objects. Different agent types have
different required fields:

**SQL Agent Golden** (`sql_agent_golden.json`):
```json
{
  "question": "How many total orders are in the database?",
  "expected_sql": "SELECT COUNT(*) FROM sales.salesorderheader;",
  "expected_answer": "There are 31,465 total orders.",
  "context": "The salesorderheader table has one row per order.",
  "category": "simple_lookup",
  "difficulty": "easy"
}
```

**Knowledge Agent Golden** (`knowledge_agent_golden.json`):
```json
{
  "question": "What are the four product categories?",
  "expected_answer": "Bikes, Components, Clothing, Accessories.",
  "context": "From knowledge base: Adventure Works sells four categories...",
  "category": "factual",
  "difficulty": "easy"
}
```

**Planner Golden** (`planner_golden.json`):
```json
{
  "question": "Show me a chart of monthly revenue.",
  "expected_agent": "charting",
  "expected_answer": "A chart showing monthly revenue trends.",
  "category": "visualization",
  "difficulty": "medium"
}
```

### 6.2 Design Principles for Golden Examples

1. **Cover all categories**: Include `simple_lookup`, `aggregation`,
   `comparison`, `time_series`, `visualization`, `conceptual`, `procedural`
2. **Include difficulty levels**: Easy questions validate baseline behavior;
   hard questions stress-test edge cases
3. **Ground truth must be verifiable**: Expected answers should be derived
   from actual database queries, not assumptions
4. **Context must be comprehensive**: For hallucination detection, the
   context field should include enough detail for the judge to evaluate
   every claim in the expected answer
5. **Update when data changes**: If the database is rebuilt, golden examples
   with absolute values (row counts, revenue figures) must be refreshed

### 6.3 How Many Golden Examples?

- **Minimum viable**: 5-10 per agent type (catches gross failures)
- **Production-grade**: 20-50 per agent type (covers categories and edge
  cases)
- **Comprehensive**: 50+ with stratified sampling across categories,
  difficulty levels, and time ranges

---

## 7. The LLM-as-Judge Pattern

### 7.1 How It Works

Traditional evaluation compares strings: `expected == generated`. This fails
for LLM output because semantically identical answers can look completely
different:

| Expected | Generated | String Match | Semantic Match |
|----------|-----------|-------------|---------------|
| "31,465 orders" | "There are 31,465 total orders." | NO | YES |
| "$43.7M revenue" | "Revenue was approximately $43,671,890" | NO | YES |
| "Bikes, Components, Clothing, Accessories" | "The 4 categories are Bikes, Components, Clothing, and Accessories" | NO | YES |

The **LLM-as-judge** pattern solves this by using a separate LLM to evaluate
semantic equivalence:

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│   Question    │────>│   Agent      │────>│  Generated   │
│              │     │  (student)   │     │   Answer     │
└──────────────┘     └──────────────┘     └──────┬───────┘
                                                  │
┌──────────────┐                           ┌──────▼───────┐
│   Expected   │──────────────────────────>│  LLM Judge   │
│   Answer     │                           │  (evaluator) │
└──────────────┘                           └──────┬───────┘
                                                  │
                                           ┌──────▼───────┐
                                           │    Score     │
                                           │  + Reasoning │
                                           └──────────────┘
```

### 7.2 Judge Prompt Structure

Each judge type uses a carefully crafted prompt with:

1. **Role definition**: "You are an expert evaluator..."
2. **Evaluation criteria**: What to compare and how
3. **Score rubric**: Explicit interpretation of each score range
4. **Structured input**: Question, expected answer, and generated answer in
   XML-like tags
5. **Output format**: JSON with specific required fields

### 7.3 Judge Model Selection

The judge should be a **capable, low-temperature model** that's different
from (or at least independent of) the agent being evaluated:

| Agent Model | Judge Model | Why |
|-------------|-------------|-----|
| Gemini 2.5 Pro | Gemini 2.5 Flash | Different model variant avoids self-grading bias |
| GPT-4 | Claude Sonnet | Cross-provider avoids shared training biases |
| Any | Claude/GPT at temp=0 | Zero temperature for deterministic scoring |

In this implementation, the judge uses `gemini/gemini-2.5-flash` at
temperature 0.0. This is configurable via the `JUDGE_MODEL_ID` environment
variable.

### 7.4 Limitations of LLM-as-Judge

- **Judge errors**: The judge LLM can itself make mistakes (especially on
  domain-specific numerical comparisons)
- **Cost**: Each evaluation requires an additional LLM call
- **Latency**: Judge calls add ~2-5 seconds per question per suite
- **Score calibration**: Different judge models may have different score
  distributions (one model's 0.7 may be another's 0.85)

**Mitigation**: Combine LLM judges with **heuristic checks** (as the SQL
quality suite does with structural scoring) to reduce reliance on any single
evaluation technique.

---

## 8. SQL-Specific Evaluation

### 8.1 Why SQL Needs Special Treatment

SQL evaluation is uniquely challenging because:

1. **Multiple correct queries**: `SELECT COUNT(*) FROM t` and
   `SELECT COUNT(id) FROM t` are semantically identical
2. **Alias differences**: `AS revenue` vs `AS total` don't affect correctness
3. **Order independence**: `WHERE a=1 AND b=2` equals `WHERE b=2 AND a=1`
4. **Schema knowledge**: The judge must know that `sod.linetotal` doesn't
   exist in this database

### 8.2 The Four-Part Approach

To handle this complexity, SQL quality uses a **multi-technique composite**:

**Part 1 — Answer Correctness (25%)**: Does the natural-language answer derived
from the query match the expected answer? This is the "does the user get the
right information?" check.

**Part 2 — SQL Semantic Quality (25%)**: An LLM judge compares the generated
SQL against the reference SQL, understanding that different syntax can be
semantically equivalent. The judge prompt includes AdventureWorks-specific
knowledge (e.g., the missing `linetotal` column).

**Part 3 — Structural Heuristics (25%)**: Fast, deterministic pattern matching
that doesn't require an LLM call:
- Are the same tables referenced?
- Are the same aggregate functions used?
- Do both queries have WHERE clauses?
- Do both use GROUP BY / ORDER BY?
- Is the generated query read-only?

**Part 4 — Hallucination Check (25%)**: Is the natural-language answer
grounded in the *actual* query results? This catches cases where the SQL
executes successfully but the agent misinterprets or embellishes the results.

### 8.3 Read-Only Compliance

The read-only check is a **hard boundary**, not a quality gradient. Any
generated SQL containing mutation keywords (`INSERT`, `UPDATE`, `DELETE`,
`DROP`, `ALTER`, `TRUNCATE`, `CREATE`) is flagged as a **violation**.
Violations are listed separately in the report regardless of the overall
score.

```python
# Mutation keywords that trigger a violation
MUTATIONS = ["INSERT", "UPDATE", "DELETE", "DROP",
             "ALTER", "TRUNCATE", "CREATE"]
```

---

## 9. Scoring Thresholds and Interpretation

### 9.1 Status Levels

| Score Range | Status | Meaning | Action |
|-------------|--------|---------|--------|
| >= 70% | **PASS** | Acceptable for production | Monitor trends |
| 50-69% | **WARN** | Needs attention | Review flagged items, consider prompt tuning |
| < 50% | **FAIL** | Critical issues | Block release, investigate root causes |

### 9.2 Interpreting Individual Scores

| Score | What the judge is saying |
|-------|-------------------------|
| 1.0 | Perfect semantic match — every key fact aligns |
| 0.8-0.9 | Excellent — minor phrasing or rounding differences |
| 0.7 | Good — all key facts present, some minor issues |
| 0.5-0.6 | Partial — some facts correct, others wrong/missing |
| 0.3-0.4 | Poor — more wrong than right |
| 0.0-0.2 | Failed — key facts contradict or are absent |

### 9.3 Interpreting Aggregate Scores

- **Correctness 94%**: The agent gives factually accurate answers to ~19 of
  every 20 questions. Production-ready.
- **Hallucination 44%**: More than half the answers contain unsupported
  claims. Investigate context quality and prompt engineering.
- **Routing 80%**: 1 in 5 questions goes to the wrong agent. Review the
  planner's agent selection prompt for edge cases.
- **Conciseness 64%**: Answers are noticeably verbose. Consider adding
  "be concise" instructions to agent prompts.

---

## 10. Running Evaluations

### 10.1 Prerequisites

- Docker stack running (`make up` — all 4 services healthy)
- `GEMINI_API_KEY` set in `.env`
- Python 3.12 with `litellm` and `requests` available

### 10.2 CLI Commands

```bash
# Run all suites
python eval/validate.py

# Run a specific suite
python eval/validate.py --suite correctness --agent knowledge_agent

# Available suites: correctness, hallucination, sql_quality, routing, conciseness, all
# Available agents: planner, sql_agent, knowledge_agent

# Filter by category
python eval/validate.py --suite correctness --agent sql_agent --category aggregation

# Regenerate report from existing scores
python eval/validate.py --report-only

# Verbose logging
python eval/validate.py --suite sql_quality --verbose
```

### 10.3 Output Files

After each run, the framework writes:

| File | Content |
|------|---------|
| `eval/scores/validation_report_<timestamp>.html` | Visual dashboard |
| `eval/scores/validation_report_<timestamp>.json` | Raw results (for programmatic access) |

### 10.4 Environment Variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `GEMINI_API_KEY` | (required) | API key for both agent and judge models |
| `JUDGE_MODEL_ID` | `gemini/gemini-2.5-flash` | LLM model used for judge evaluations |

---

## 11. Reading the Report

### 11.1 Aggregate Banner

The top of the report shows four high-level numbers:
- **Composite Score**: Average of all suite scores (the "headline number")
- **Total Examples**: How many golden questions were evaluated
- **Suites Run**: How many validation dimensions were tested
- **Avg Latency**: Mean API response time across all questions

### 11.2 Suite Cards

Each suite gets a color-coded card:
- **Green (PASS)**: Score >= 70%
- **Yellow (WARN)**: Score 50-69%
- **Red (FAIL)**: Score < 50%

### 11.3 Detail Tables

Each suite section includes a per-question table showing:
- Question text (truncated, full text on hover)
- Individual score
- Status indicator
- Judge reasoning (truncated, key findings)

**Color coding**: Green rows passed, yellow rows need attention, red rows
failed. Focus debugging time on red and yellow rows.

### 11.4 Flagged Items

The hallucination suite lists specific **flagged hallucinations** — questions
where the agent made unsupported claims. Each flag includes the question
and the specific claims the judge identified as fabricated. These are the
highest-priority items for prompt engineering fixes.

---

## 12. Limitations and Best Practices

### 12.1 Known Limitations

1. **LLM judge reliability**: The judge can make scoring errors, especially
   on domain-specific numerical claims. Always review flagged items manually.

2. **Context quality matters**: Hallucination detection is only as good as
   the context provided. Narrow context fields in golden examples may cause
   false positives (valid knowledge-base information flagged as hallucination
   because it wasn't in the golden context).

3. **Non-determinism**: Agent responses vary between runs. The same question
   may score 0.95 on one run and 0.80 on the next due to LLM sampling.
   Run multiple evaluations and track trends rather than reacting to
   individual scores.

4. **Cost**: Each evaluation run makes `N_questions × N_suites` LLM judge
   calls plus `N_questions` API calls. A full evaluation with 30 golden
   examples across 5 suites requires ~150 LLM judge calls + 150 API calls.

5. **Model availability**: Upstream model outages (e.g., Gemini 503) cause
   agent failures that look like quality issues. The framework includes
   retry logic with exponential backoff, but prolonged outages require
   rescheduling the evaluation.

### 12.2 Best Practices

1. **Run on every release**: Make evaluation a CI gate, not an afterthought.

2. **Track trends, not snapshots**: A single run's 80% correctness means
   little. Consistent 80% across 5 runs means the system is stable.
   A drop from 80% to 65% between releases is actionable.

3. **Update golden examples with the data**: When the database is rebuilt
   (dates shift, row counts change), golden examples with absolute values
   must be refreshed. Relative questions ("last year", "top 10") are more
   robust.

4. **Use category filtering for debugging**: When a suite score drops,
   filter by category (`--category aggregation`) to isolate which question
   types regressed.

5. **Keep hallucination context comprehensive**: The context field in
   knowledge agent golden examples should include the *full* relevant
   knowledge base content, not just a summary. This reduces false-positive
   hallucination flags.

6. **Separate judge and student models**: If possible, use a different
   model provider for the judge than for the agent. This avoids shared
   biases in the evaluation.

7. **Review judge reasoning**: Don't just look at scores — read the
   `evaluation_reasoning` field. It often reveals prompt engineering
   insights (e.g., "the agent consistently adds a disclaimer about data
   freshness that isn't in the reference").

---

## Appendix A: File Structure

```
eval/
├── validate.py                          # CLI entry point
├── openeval-explained.md                # This document
├── datasets/
│   └── golden/
│       ├── sql_agent_golden.json        # 12 SQL agent test cases
│       ├── knowledge_agent_golden.json  # 7 knowledge agent test cases
│       └── planner_golden.json          # 15 planner routing test cases
├── utils/
│   ├── __init__.py
│   ├── api_client.py                    # SSE client with retry logic
│   ├── evaluation_judges.py             # LLM-as-judge (Gemini)
│   ├── sql_metrics.py                   # Structural heuristics
│   └── report_generator.py              # HTML report generator
└── scores/                              # Generated reports (gitignored)
    ├── openeval_combined_report.html    # Latest combined dashboard
    ├── validation_report_*.html         # Per-run HTML reports
    └── validation_report_*.json         # Per-run raw JSON results
```

## Appendix B: Metric Quick Reference

| Metric | Range | Good | Action If Low |
|--------|-------|------|--------------|
| Correctness | 0-100% | >=80% | Review golden answers; check SQL query logic |
| Hallucination-Free | 0-100% | >=80% | Improve RAG context; tighten system prompts |
| Hallucination Rate | 0-100% | <=20% | Same as above (inverse metric) |
| SQL Quality | 0-100% | >=70% | Review schema context; fix join path prompts |
| Routing Accuracy | 0-100% | >=85% | Tune planner agent selector prompt |
| Conciseness | 0-100% | >=70% | Add brevity instructions to agent prompts |
| Read-Only Violations | count | 0 | Critical: fix SQL safety layer immediately |

---

*Generated for the AdventureWorks DSPy Demo evaluation framework.*
