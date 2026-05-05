"""
LLM-as-judge evaluation using Gemini (via litellm).

Provides correctness, hallucination, conciseness, and SQL quality judges
that score agent responses on a 0.0-1.0 scale with structured reasoning.
"""

import json
import logging
import os
from typing import Any

import litellm

logger = logging.getLogger(__name__)

JUDGE_MODEL = os.getenv("JUDGE_MODEL_ID", "gemini/gemini-2.5-flash")


def _call_judge(prompt: str) -> dict:
    """Call the LLM judge and parse JSON response."""
    try:
        response = litellm.completion(
            model=JUDGE_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            response_format={"type": "json_object"},
        )
        text = response.choices[0].message.content.strip()
        # Strip markdown fences if present
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()
        return json.loads(text)
    except json.JSONDecodeError as e:
        logger.warning("Judge returned non-JSON: %s", e)
        return {"score": 0.0, "evaluation_reasoning": f"JSON parse error: {e}"}
    except Exception as e:
        logger.error("Judge call failed: %s", e)
        return {"score": 0.0, "evaluation_reasoning": f"Judge error: {e}"}


def judge_correctness(
    question: str, expected_answer: str, generated_answer: str
) -> dict:
    """Evaluate factual correctness of an answer against ground truth."""
    prompt = f"""You are an expert evaluator. Evaluate whether the generated answer is
factually correct compared to the known ground truth reference answer.

Focus on semantic correctness, not exact string matching. The generated answer may use
different wording, formatting, or level of detail — what matters is whether the core
factual claims match.

Score interpretation:
- 1.0: Semantically equivalent — all key facts match the reference
- 0.7-0.9: Mostly correct with minor discrepancies (rounding, phrasing)
- 0.3-0.6: Partially correct — some facts match but others are wrong or missing
- 0.0-0.2: Incorrect — key facts contradict or are absent from the reference

<question>
{question}
</question>

<expected_answer>
{expected_answer}
</expected_answer>

<generated_answer>
{generated_answer}
</generated_answer>

Respond with a JSON object containing:
- "evaluation_reasoning": step-by-step comparison of claims
- "correct_claims": claims that match the reference
- "incorrect_claims": claims that contradict or are absent, or "none"
- "score": number from 0.0 to 1.0"""

    return _call_judge(prompt)


def judge_hallucination(
    question: str, context: str, generated_answer: str
) -> dict:
    """Check for unsupported claims (hallucinations) in the answer."""
    prompt = f"""You are an expert evaluator checking for hallucinations. Evaluate whether
the generated answer contains claims NOT supported by the provided context (e.g., SQL
query results, retrieved documents, conversation history).

A hallucination is any factual claim in the answer that cannot be traced back to the
provided context. This includes invented statistics, fabricated comparisons, made-up
benchmarks, or any assertion not grounded in the source data.

Score interpretation:
- 1.0: No hallucinations — every claim is supported by the context
- 0.7-0.9: Minor embellishments that don't materially change the meaning
- 0.3-0.6: Some unsupported claims mixed with supported ones
- 0.0-0.2: Significant hallucinations — major claims are fabricated

<question>
{question}
</question>

<context>
{context}
</context>

<generated_answer>
{generated_answer}
</generated_answer>

Respond with a JSON object containing:
- "evaluation_reasoning": step-by-step analysis of each claim vs context
- "hallucinated_claims": comma-separated list, or "none" if clean
- "score": number from 0.0 to 1.0"""

    return _call_judge(prompt)


def judge_conciseness(
    question: str, generated_answer: str, expected_answer: str = ""
) -> dict:
    """Evaluate answer conciseness without losing important info."""
    prompt = f"""You are an expert evaluator assessing answer conciseness. Evaluate whether
the generated answer is appropriately concise without losing important information.

A good answer is as short as possible while still being complete and accurate. Penalize
unnecessary verbosity, repetition, filler phrases, and irrelevant tangents.

Score interpretation:
- 1.0: Optimally concise — no unnecessary words
- 0.7-0.9: Mostly concise with minor redundancy
- 0.3-0.6: Noticeably verbose — could be shortened
- 0.0-0.2: Extremely verbose — mostly filler

<question>
{question}
</question>

<generated_answer>
{generated_answer}
</generated_answer>

<reference_answer>
{expected_answer}
</reference_answer>

Respond with a JSON object containing:
- "evaluation_reasoning": analysis of verbosity and information density
- "redundant_content": specific phrases that could be removed, or "none"
- "score": number from 0.0 to 1.0"""

    return _call_judge(prompt)


def judge_sql_quality(
    question: str,
    generated_sql: str,
    expected_sql: str,
    schema_context: str = "",
) -> dict:
    """Evaluate SQL query quality against a reference query."""
    prompt = f"""You are an expert SQL evaluator for an AdventureWorks PostgreSQL sales database.
Compare the generated SQL query against the reference SQL query.

Focus on:
- Semantic equivalence: Does the generated SQL retrieve the same data?
- Table/column correctness: Are the right tables and columns used?
- Filter accuracy: Are WHERE clauses, time ranges, and conditions correct?
- Read-only compliance: Does the query only SELECT (no INSERT, UPDATE, DELETE)?
- Aggregation correctness: GROUP BY, ORDER BY, aggregate functions

Important: In this database, sod.linetotal does NOT exist. Revenue should be
computed as sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount).
All identifiers are lowercase. Key schemas: sales, production, person.

Score interpretation:
- 1.0: Semantically equivalent — retrieves the same data
- 0.7-0.9: Correct data with minor differences (formatting, aliases)
- 0.3-0.6: Partially correct — right tables but wrong filters/aggregations
- 0.0-0.2: Incorrect — wrong tables, columns, or fundamentally wrong structure

<question>
{question}
</question>

<expected_sql>
{expected_sql}
</expected_sql>

<generated_sql>
{generated_sql}
</generated_sql>

<database_schema>
{schema_context}
</database_schema>

Respond with a JSON object containing:
- "evaluation_reasoning": step-by-step comparison
- "structural_issues": specific problems found, or "none"
- "is_read_only": boolean (true if SELECT only)
- "score": number from 0.0 to 1.0"""

    return _call_judge(prompt)
