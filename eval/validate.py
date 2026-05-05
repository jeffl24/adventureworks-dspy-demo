#!/usr/bin/env python3
"""
OpenEval validation runner for the AdventureWorks DSPy agent stack.

Runs golden-dataset evaluations against the live API and generates
an HTML report with correctness, hallucination, SQL quality, and
routing metrics.

Usage:
    python eval/validate.py                      # Run all suites
    python eval/validate.py --suite correctness  # Single suite
    python eval/validate.py --suite sql_quality --agent sql
    python eval/validate.py --report-only        # Re-generate from scores/
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path

# Add project root to path so litellm can find .env
sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.api_client import send_question
from utils.evaluation_judges import (
    judge_correctness,
    judge_hallucination,
    judge_conciseness,
    judge_sql_quality,
)
from utils.sql_metrics import sql_structural_score, sql_read_only_check
from utils.report_generator import generate_html_report

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

DATASETS_DIR = Path(__file__).parent / "datasets" / "golden"
SCORES_DIR = Path(__file__).parent / "scores"


def load_golden(agent_type: str, category: str | None = None) -> list[dict]:
    """Load golden dataset for an agent type."""
    path = DATASETS_DIR / f"{agent_type}_golden.json"
    if not path.exists():
        logger.error("Golden dataset not found: %s", path)
        return []
    with open(path) as f:
        data = json.load(f)
    if category:
        data = [d for d in data if d.get("category") == category]
    logger.info("Loaded %d golden examples from %s", len(data), path.name)
    return data


# ─── Correctness Suite ─────────────────────────────────────────────
def run_correctness_suite(
    agent_type: str, category: str | None = None
) -> dict:
    """Evaluate factual correctness against golden answers."""
    golden = load_golden(agent_type, category)
    if not golden:
        return {"overall_score": 0.0, "total_examples": 0, "per_question": []}

    per_question = []
    scores = []

    for i, example in enumerate(golden, 1):
        question = example["question"]
        expected = example.get("expected_answer", example.get("answer", ""))

        logger.info("Correctness %d/%d: %s", i, len(golden), question[:60])
        api_result = send_question(question)
        generated = api_result["answer"]

        judge_result = judge_correctness(question, expected, generated)
        score = max(0.0, min(1.0, float(judge_result.get("score", 0.0))))
        scores.append(score)

        per_question.append({
            "question": question,
            "expected_answer": expected,
            "generated_answer": generated,
            "score": score,
            "reasoning": judge_result.get("evaluation_reasoning", ""),
            "correct_claims": judge_result.get("correct_claims", ""),
            "incorrect_claims": judge_result.get("incorrect_claims", ""),
            "agent_used": api_result.get("agent_name"),
            "latency_seconds": api_result.get("latency_seconds", 0),
        })
        logger.info("  Score: %.2f  (agent=%s, %.1fs)",
                     score, api_result.get("agent_name"), api_result.get("latency_seconds", 0))

    overall = sum(scores) / len(scores) if scores else 0.0
    return {
        "overall_score": round(overall, 4),
        "total_examples": len(golden),
        "per_question": per_question,
    }


# ─── Hallucination Suite ───────────────────────────────────────────
def run_hallucination_suite(
    agent_type: str, category: str | None = None
) -> dict:
    """Check for unsupported claims in agent responses."""
    golden = load_golden(agent_type, category)
    golden_with_ctx = [g for g in golden if g.get("context")]
    if not golden_with_ctx:
        return {"overall_score": 1.0, "total_examples": 0, "hallucination_rate": 0.0,
                "per_question": [], "flagged_hallucinations": []}

    per_question = []
    scores = []
    flagged = []

    for i, example in enumerate(golden_with_ctx, 1):
        question = example["question"]
        context = example["context"]

        logger.info("Hallucination %d/%d: %s", i, len(golden_with_ctx), question[:60])
        api_result = send_question(question)
        generated = api_result["answer"]

        # Use actual query results as context if available
        actual_context = context
        if api_result.get("query_results"):
            actual_context = json.dumps(api_result["query_results"], default=str)

        judge_result = judge_hallucination(question, actual_context, generated)
        score = max(0.0, min(1.0, float(judge_result.get("score", 0.0))))
        scores.append(score)

        entry = {
            "question": question,
            "generated_answer": generated,
            "score": score,
            "reasoning": judge_result.get("evaluation_reasoning", ""),
            "hallucinated_claims": judge_result.get("hallucinated_claims", "none"),
            "latency_seconds": api_result.get("latency_seconds", 0),
        }
        per_question.append(entry)

        if score < 0.80:
            flagged.append(entry)

        logger.info("  Score: %.2f  claims=%s", score,
                     judge_result.get("hallucinated_claims", "none")[:60])

    overall = sum(scores) / len(scores) if scores else 1.0
    hallucination_rate = len([s for s in scores if s < 0.80]) / len(scores) if scores else 0.0

    return {
        "overall_score": round(overall, 4),
        "hallucination_rate": round(hallucination_rate, 4),
        "total_examples": len(golden_with_ctx),
        "per_question": per_question,
        "flagged_hallucinations": flagged,
    }


# ─── SQL Quality Suite ─────────────────────────────────────────────
def run_sql_quality_suite(category: str | None = None) -> dict:
    """Evaluate SQL agent with a 4-part weighted score."""
    golden = load_golden("sql_agent", category)
    if not golden:
        return {"overall_score": 0.0, "total_examples": 0, "per_question": [],
                "readonly_violations": []}

    per_question = []
    scores = []
    readonly_violations = []

    for i, example in enumerate(golden, 1):
        question = example["question"]
        expected_sql = example.get("expected_sql", "")
        expected_answer = example.get("expected_answer", "")
        context = example.get("context", "")

        logger.info("SQL Quality %d/%d: %s", i, len(golden), question[:60])
        api_result = send_question(question)
        generated_answer = api_result["answer"]
        generated_sql = api_result.get("sql_query") or ""

        # 1. Answer correctness (25%)
        ans_result = judge_correctness(question, expected_answer, generated_answer)
        answer_score = max(0.0, min(1.0, float(ans_result.get("score", 0.0))))

        # 2. SQL quality via LLM judge (25%)
        sql_judge_score = 0.0
        sql_reasoning = ""
        if generated_sql and expected_sql:
            sql_result = judge_sql_quality(question, generated_sql, expected_sql)
            sql_judge_score = max(0.0, min(1.0, float(sql_result.get("score", 0.0))))
            sql_reasoning = sql_result.get("evaluation_reasoning", "")

        # 3. Structural heuristics (25%)
        structural_score = 0.0
        structural_details = {}
        if generated_sql and expected_sql:
            struct = sql_structural_score(generated_sql, expected_sql)
            structural_score = struct["score"]
            structural_details = struct.get("checks", {})

        # 4. Hallucination check (25%)
        halluc_score = 1.0
        if api_result.get("query_results"):
            halluc_result = judge_hallucination(
                question,
                json.dumps(api_result["query_results"], default=str),
                generated_answer,
            )
            halluc_score = max(0.0, min(1.0, float(halluc_result.get("score", 0.0))))

        # Weighted composite
        composite = (
            0.25 * answer_score
            + 0.25 * sql_judge_score
            + 0.25 * structural_score
            + 0.25 * halluc_score
        )
        scores.append(composite)

        # Check read-only
        is_readonly, violations = sql_read_only_check(generated_sql)
        if not is_readonly:
            readonly_violations.append({
                "question": question,
                "violations": violations,
            })

        per_question.append({
            "question": question,
            "generated_sql": generated_sql,
            "expected_sql": expected_sql,
            "generated_answer": generated_answer,
            "score": round(composite, 4),
            "answer_score": round(answer_score, 4),
            "sql_judge_score": round(sql_judge_score, 4),
            "structural_score": round(structural_score, 4),
            "hallucination_score": round(halluc_score, 4),
            "structural_details": structural_details,
            "sql_reasoning": sql_reasoning,
            "reasoning": ans_result.get("evaluation_reasoning", ""),
            "latency_seconds": api_result.get("latency_seconds", 0),
        })

        logger.info(
            "  Composite: %.2f (ans=%.2f sql=%.2f struct=%.2f halluc=%.2f) %.1fs",
            composite, answer_score, sql_judge_score, structural_score, halluc_score,
            api_result.get("latency_seconds", 0),
        )

    overall = sum(scores) / len(scores) if scores else 0.0
    return {
        "overall_score": round(overall, 4),
        "total_examples": len(golden),
        "per_question": per_question,
        "readonly_violations": readonly_violations,
    }


# ─── Routing Accuracy Suite ────────────────────────────────────────
def run_routing_suite(category: str | None = None) -> dict:
    """Check if the planner routes to the correct agent."""
    golden = load_golden("planner", category)
    golden_with_agent = [g for g in golden if g.get("expected_agent")]
    if not golden_with_agent:
        return {"overall_score": 0.0, "total_examples": 0, "routing_accuracy": 0.0,
                "per_question": []}

    per_question = []
    correct_count = 0

    for i, example in enumerate(golden_with_agent, 1):
        question = example["question"]
        expected_agent = example["expected_agent"]

        logger.info("Routing %d/%d: %s (expect=%s)", i, len(golden_with_agent),
                     question[:50], expected_agent)
        api_result = send_question(question)
        actual_agent = api_result.get("agent_name", "unknown")

        is_correct = actual_agent == expected_agent
        if is_correct:
            correct_count += 1

        per_question.append({
            "question": question,
            "expected_agent": expected_agent,
            "actual_agent": actual_agent,
            "score": 1.0 if is_correct else 0.0,
            "reasoning": f"Expected '{expected_agent}', got '{actual_agent}'",
            "latency_seconds": api_result.get("latency_seconds", 0),
        })

        logger.info("  %s (expected=%s, got=%s)",
                     "CORRECT" if is_correct else "WRONG",
                     expected_agent, actual_agent)

    accuracy = correct_count / len(golden_with_agent) if golden_with_agent else 0.0
    return {
        "overall_score": round(accuracy, 4),
        "routing_accuracy": round(accuracy, 4),
        "total_examples": len(golden_with_agent),
        "correct_count": correct_count,
        "per_question": per_question,
    }


# ─── Conciseness Suite ─────────────────────────────────────────────
def run_conciseness_suite(
    agent_type: str, category: str | None = None
) -> dict:
    """Evaluate answer brevity without information loss."""
    golden = load_golden(agent_type, category)
    if not golden:
        return {"overall_score": 0.0, "total_examples": 0, "per_question": []}

    per_question = []
    scores = []

    for i, example in enumerate(golden, 1):
        question = example["question"]
        expected = example.get("expected_answer", example.get("answer", ""))

        logger.info("Conciseness %d/%d: %s", i, len(golden), question[:60])
        api_result = send_question(question)
        generated = api_result["answer"]

        judge_result = judge_conciseness(question, generated, expected)
        score = max(0.0, min(1.0, float(judge_result.get("score", 0.0))))
        scores.append(score)

        per_question.append({
            "question": question,
            "generated_answer": generated,
            "score": score,
            "reasoning": judge_result.get("evaluation_reasoning", ""),
            "redundant_content": judge_result.get("redundant_content", "none"),
            "latency_seconds": api_result.get("latency_seconds", 0),
        })

    overall = sum(scores) / len(scores) if scores else 0.0
    return {
        "overall_score": round(overall, 4),
        "total_examples": len(golden),
        "per_question": per_question,
    }


# ─── Main ──────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="OpenEval validation for AdventureWorks agents"
    )
    parser.add_argument(
        "--suite",
        choices=["correctness", "hallucination", "sql_quality",
                 "routing", "conciseness", "all"],
        default="all",
        help="Validation suite to run (default: all)",
    )
    parser.add_argument(
        "--agent",
        choices=["planner", "sql_agent", "knowledge_agent"],
        default="planner",
        help="Agent golden dataset to use (default: planner)",
    )
    parser.add_argument("--category", help="Filter golden set by category")
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="Generate report from latest scores without running tests",
    )
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    if args.report_only:
        latest = sorted(SCORES_DIR.glob("validation_report_*.json"))
        if not latest:
            logger.error("No score files found in %s", SCORES_DIR)
            sys.exit(1)
        with open(latest[-1]) as f:
            suite_results = json.load(f)
        _, path = generate_html_report(suite_results)
        print(f"\nReport regenerated: {path}")
        return

    # Determine which suites to run
    if args.suite == "all":
        suites = ["correctness", "hallucination", "sql_quality", "routing", "conciseness"]
    else:
        suites = [args.suite]

    suite_results = {}
    total_start = time.time()

    for suite in suites:
        print(f"\n{'='*60}")
        print(f"  RUNNING: {suite.upper()} VALIDATION")
        print(f"{'='*60}\n")

        if suite == "correctness":
            results = run_correctness_suite(args.agent, args.category)
            suite_results[f"correctness_{args.agent}"] = {
                "suite": "correctness",
                "agent_type": args.agent,
                "results": results,
            }

        elif suite == "hallucination":
            results = run_hallucination_suite(args.agent, args.category)
            suite_results[f"hallucination_{args.agent}"] = {
                "suite": "hallucination",
                "agent_type": args.agent,
                "results": results,
            }

        elif suite == "sql_quality":
            results = run_sql_quality_suite(args.category)
            suite_results["sql_quality_sql_agent"] = {
                "suite": "sql_quality",
                "agent_type": "sql_agent",
                "results": results,
            }

        elif suite == "routing":
            results = run_routing_suite(args.category)
            suite_results["routing_planner"] = {
                "suite": "routing",
                "agent_type": "planner",
                "results": results,
            }

        elif suite == "conciseness":
            results = run_conciseness_suite(args.agent, args.category)
            suite_results[f"conciseness_{args.agent}"] = {
                "suite": "conciseness",
                "agent_type": args.agent,
                "results": results,
            }

        score = results.get("overall_score", 0)
        total = results.get("total_examples", 0)
        print(f"\n  Result: {score*100:.1f}% ({total} examples)")

    elapsed = time.time() - total_start

    # Generate report
    print(f"\n{'='*60}")
    print("  GENERATING REPORT")
    print(f"{'='*60}\n")

    _, report_path = generate_html_report(suite_results)
    print(f"  HTML Report: {report_path}")
    print(f"  Total time: {elapsed:.1f}s")
    print(f"\n  Open in browser: file://{report_path}")


if __name__ == "__main__":
    main()
