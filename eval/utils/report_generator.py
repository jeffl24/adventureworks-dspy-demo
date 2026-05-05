"""
HTML report generator for OpenEval validation results.

Generates a self-contained HTML dashboard with metrics cards,
per-question detail tables, and methodology documentation.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

SCORES_DIR = Path(__file__).parent.parent / "scores"


def _status_class(score: float) -> str:
    if score >= 0.70:
        return "pass"
    elif score >= 0.50:
        return "warn"
    return "fail"


def _status_label(score: float) -> str:
    if score >= 0.70:
        return "PASS"
    elif score >= 0.50:
        return "WARN"
    return "FAIL"


def _pct(val: float) -> str:
    return f"{val * 100:.1f}%"


def generate_html_report(
    suite_results: dict[str, Any],
    output_path: str | None = None,
) -> str:
    """
    Generate a self-contained HTML report from validation results.

    Args:
        suite_results: Dict mapping suite keys to result dicts.
        output_path: Where to write the HTML file.

    Returns:
        The HTML string.
    """
    ts = datetime.now()
    ts_str = ts.strftime("%Y-%m-%d %H:%M:%S")
    ts_file = ts.strftime("%Y-%m-%d_%H-%M-%S")

    suites = set()
    agents = set()
    for key, data in suite_results.items():
        suites.add(data.get("suite", key))
        agents.add(data.get("agent_type", "unknown"))

    # Build summary cards
    summary_cards = []
    for key, data in suite_results.items():
        suite = data.get("suite", key)
        agent = data.get("agent_type", "unknown")
        results = data.get("results", {})
        score = results.get("overall_score", 0.0)
        total = results.get("total_examples", 0)
        status = _status_label(score)
        cls = _status_class(score)
        summary_cards.append(
            f"""<div class="card {cls}">
  <div class="card-title">{suite.replace('_', ' ').title()}</div>
  <div class="card-agent">{agent}</div>
  <div class="card-score">{_pct(score)}</div>
  <div class="card-status">{status}</div>
  <div class="card-detail">{total} examples</div>
</div>"""
        )

    # Build detail sections
    detail_sections = []
    for key, data in suite_results.items():
        suite = data.get("suite", key)
        agent = data.get("agent_type", "unknown")
        results = data.get("results", {})
        score = results.get("overall_score", 0.0)
        per_q = results.get("per_question", [])

        section = f"""<div class="section">
  <h2>{suite.replace('_', ' ').title()} — {agent.title()} Agent</h2>
  <p class="overall">Overall Score: <span class="{_status_class(score)}">{_pct(score)}</span></p>
"""
        # Extra metrics
        extras = []
        if "hallucination_rate" in results:
            extras.append(
                f"Hallucination Rate: {_pct(results['hallucination_rate'])}"
            )
        if "routing_accuracy" in results:
            extras.append(
                f"Routing Accuracy: {_pct(results['routing_accuracy'])}"
            )
        if "readonly_violations" in results:
            vcount = len(results["readonly_violations"])
            extras.append(f"Read-Only Violations: {vcount}")
        if extras:
            section += (
                '  <p class="extras">' + " &bull; ".join(extras) + "</p>\n"
            )

        # Per-question table
        if per_q:
            section += """  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Question</th>
        <th>Score</th>
        <th>Status</th>
        <th>Details</th>
      </tr>
    </thead>
    <tbody>
"""
            for i, q in enumerate(per_q, 1):
                q_score = q.get("score", 0.0)
                q_cls = _status_class(q_score)
                q_text = q.get("question", "")[:80]
                reasoning = q.get("reasoning", q.get("evaluation_reasoning", ""))
                if len(reasoning) > 200:
                    reasoning = reasoning[:200] + "..."
                reasoning_escaped = (
                    reasoning.replace("&", "&amp;")
                    .replace("<", "&lt;")
                    .replace(">", "&gt;")
                    .replace('"', "&quot;")
                )
                section += f"""      <tr class="{q_cls}">
        <td>{i}</td>
        <td title="{q.get('question', '')}">{q_text}</td>
        <td>{_pct(q_score)}</td>
        <td class="status-cell">{_status_label(q_score)}</td>
        <td class="detail-cell">{reasoning_escaped}</td>
      </tr>
"""
            section += "    </tbody>\n  </table>\n"

        # Flagged hallucinations
        flagged = results.get("flagged_hallucinations", [])
        if flagged:
            section += '  <div class="flagged">\n'
            section += "    <h3>Flagged Hallucinations</h3>\n    <ul>\n"
            for f in flagged:
                section += f'      <li><strong>{f.get("question", "")}</strong>: {f.get("hallucinated_claims", "")}</li>\n'
            section += "    </ul>\n  </div>\n"

        section += "</div>\n"
        detail_sections.append(section)

    # Aggregate metrics
    all_scores = []
    for data in suite_results.values():
        all_scores.append(data.get("results", {}).get("overall_score", 0.0))
    avg_score = sum(all_scores) / len(all_scores) if all_scores else 0.0

    total_examples = sum(
        data.get("results", {}).get("total_examples", 0)
        for data in suite_results.values()
    )

    avg_latency_vals = []
    for data in suite_results.values():
        for q in data.get("results", {}).get("per_question", []):
            if "latency_seconds" in q:
                avg_latency_vals.append(q["latency_seconds"])
    avg_latency = (
        sum(avg_latency_vals) / len(avg_latency_vals) if avg_latency_vals else 0.0
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>OpenEval Validation Report — AdventureWorks</title>
<style>
  :root {{
    --pass: #22c55e; --pass-bg: #f0fdf4;
    --warn: #f59e0b; --warn-bg: #fffbeb;
    --fail: #ef4444; --fail-bg: #fef2f2;
    --bg: #f8fafc; --card-bg: #ffffff;
    --text: #1e293b; --muted: #64748b;
    --border: #e2e8f0;
  }}
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    background: var(--bg); color: var(--text);
    line-height: 1.6; padding: 2rem;
  }}
  .container {{ max-width: 1200px; margin: 0 auto; }}
  h1 {{ font-size: 1.8rem; margin-bottom: 0.25rem; }}
  .subtitle {{ color: var(--muted); margin-bottom: 2rem; font-size: 0.9rem; }}

  /* Aggregate banner */
  .aggregate {{
    display: flex; gap: 2rem; margin-bottom: 2rem; padding: 1.5rem;
    background: var(--card-bg); border-radius: 12px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.1);
  }}
  .agg-item {{ text-align: center; flex: 1; }}
  .agg-label {{ font-size: 0.8rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }}
  .agg-value {{ font-size: 2rem; font-weight: 700; }}
  .agg-value.pass {{ color: var(--pass); }}
  .agg-value.warn {{ color: var(--warn); }}
  .agg-value.fail {{ color: var(--fail); }}

  /* Summary cards */
  .cards {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 1rem; margin-bottom: 2rem; }}
  .card {{
    background: var(--card-bg); border-radius: 10px; padding: 1.25rem;
    box-shadow: 0 1px 3px rgba(0,0,0,0.08); border-left: 4px solid;
  }}
  .card.pass {{ border-color: var(--pass); background: var(--pass-bg); }}
  .card.warn {{ border-color: var(--warn); background: var(--warn-bg); }}
  .card.fail {{ border-color: var(--fail); background: var(--fail-bg); }}
  .card-title {{ font-weight: 600; font-size: 0.95rem; }}
  .card-agent {{ font-size: 0.8rem; color: var(--muted); margin-bottom: 0.5rem; }}
  .card-score {{ font-size: 1.8rem; font-weight: 700; }}
  .card-status {{ font-size: 0.75rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; }}
  .card-detail {{ font-size: 0.8rem; color: var(--muted); margin-top: 0.25rem; }}

  /* Detail sections */
  .section {{
    background: var(--card-bg); border-radius: 10px; padding: 1.5rem;
    box-shadow: 0 1px 3px rgba(0,0,0,0.08); margin-bottom: 1.5rem;
  }}
  .section h2 {{ font-size: 1.2rem; margin-bottom: 0.75rem; }}
  .overall {{ font-size: 1.1rem; margin-bottom: 1rem; }}
  .overall .pass {{ color: var(--pass); font-weight: 700; }}
  .overall .warn {{ color: var(--warn); font-weight: 700; }}
  .overall .fail {{ color: var(--fail); font-weight: 700; }}
  .extras {{ font-size: 0.85rem; color: var(--muted); margin-bottom: 1rem; }}

  table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
  th {{ text-align: left; padding: 0.6rem 0.75rem; border-bottom: 2px solid var(--border); color: var(--muted); font-weight: 600; }}
  td {{ padding: 0.6rem 0.75rem; border-bottom: 1px solid var(--border); }}
  tr.pass td {{ background: var(--pass-bg); }}
  tr.warn td {{ background: var(--warn-bg); }}
  tr.fail td {{ background: var(--fail-bg); }}
  .status-cell {{ font-weight: 600; }}
  tr.pass .status-cell {{ color: var(--pass); }}
  tr.warn .status-cell {{ color: var(--warn); }}
  tr.fail .status-cell {{ color: var(--fail); }}
  .detail-cell {{ font-size: 0.8rem; color: var(--muted); max-width: 350px; }}

  .flagged {{ margin-top: 1rem; padding: 1rem; background: var(--fail-bg); border-radius: 8px; }}
  .flagged h3 {{ color: var(--fail); font-size: 1rem; margin-bottom: 0.5rem; }}
  .flagged li {{ margin-left: 1.5rem; margin-bottom: 0.4rem; font-size: 0.85rem; }}

  /* Methodology */
  .methodology {{
    background: var(--card-bg); border-radius: 10px; padding: 1.5rem;
    box-shadow: 0 1px 3px rgba(0,0,0,0.08); margin-top: 2rem;
  }}
  .methodology h2 {{ font-size: 1.2rem; margin-bottom: 1rem; }}
  .methodology h3 {{ font-size: 1rem; margin: 1rem 0 0.5rem; color: var(--muted); }}
  .methodology p, .methodology li {{ font-size: 0.85rem; line-height: 1.7; }}
  .methodology ul {{ margin-left: 1.5rem; margin-bottom: 0.75rem; }}
  .methodology code {{ background: #f1f5f9; padding: 0.15rem 0.4rem; border-radius: 4px; font-size: 0.8rem; }}

  footer {{ text-align: center; margin-top: 2rem; font-size: 0.8rem; color: var(--muted); }}
</style>
</head>
<body>
<div class="container">
  <h1>OpenEval Validation Report</h1>
  <p class="subtitle">
    Generated: {ts_str} &bull;
    Framework: OpenEval (LLM-as-Judge via Gemini) &bull;
    Suites: {', '.join(sorted(suites))} &bull;
    Agents: {', '.join(sorted(agents))}
  </p>

  <div class="aggregate">
    <div class="agg-item">
      <div class="agg-label">Composite Score</div>
      <div class="agg-value {_status_class(avg_score)}">{_pct(avg_score)}</div>
    </div>
    <div class="agg-item">
      <div class="agg-label">Total Examples</div>
      <div class="agg-value">{total_examples}</div>
    </div>
    <div class="agg-item">
      <div class="agg-label">Suites Run</div>
      <div class="agg-value">{len(suite_results)}</div>
    </div>
    <div class="agg-item">
      <div class="agg-label">Avg Latency</div>
      <div class="agg-value">{avg_latency:.1f}s</div>
    </div>
  </div>

  <div class="cards">
    {''.join(summary_cards)}
  </div>

  {''.join(detail_sections)}

  <div class="methodology">
    <h2>Methodology</h2>
    <h3>Evaluation Framework</h3>
    <p>This report was generated by the <strong>OpenEval</strong> validation framework,
    which uses an <strong>LLM-as-judge</strong> pattern to evaluate agent responses
    across multiple quality dimensions.</p>

    <h3>Judge Model</h3>
    <p>All scoring is performed by <code>gemini/gemini-2.5-flash</code> (configurable
    via <code>JUDGE_MODEL_ID</code>). The judge receives structured prompts with
    the question, expected answer, and generated answer, then returns a JSON
    evaluation with reasoning and a 0.0&ndash;1.0 score.</p>

    <h3>Scoring Thresholds</h3>
    <ul>
      <li><strong>PASS</strong> (&ge; 70%): Acceptable quality for production use</li>
      <li><strong>WARN</strong> (&ge; 50%): Needs attention &mdash; review flagged items</li>
      <li><strong>FAIL</strong> (&lt; 50%): Critical quality issues &mdash; requires immediate remediation</li>
    </ul>

    <h3>Validation Suites</h3>
    <ul>
      <li><strong>Correctness</strong> &mdash; Semantic accuracy vs ground truth golden examples</li>
      <li><strong>Hallucination</strong> &mdash; Claims not supported by query results or knowledge base</li>
      <li><strong>SQL Quality</strong> &mdash; Structural and semantic SQL correctness (4-part weighted score)</li>
      <li><strong>Routing</strong> &mdash; Planner selects the correct agent for each question type</li>
      <li><strong>Conciseness</strong> &mdash; Answer brevity without information loss</li>
    </ul>

    <h3>SQL Quality Scoring</h3>
    <p>SQL quality uses a 4-part weighted composite:</p>
    <ul>
      <li>Answer correctness (25%) &mdash; LLM judge on the natural language answer</li>
      <li>SQL semantic quality (25%) &mdash; LLM judge comparing generated vs expected SQL</li>
      <li>Structural heuristics (25%) &mdash; Table overlap, aggregate match, clause checks, read-only</li>
      <li>Hallucination check (25%) &mdash; Answer grounded in actual query results</li>
    </ul>
  </div>

  <footer>
    OpenEval Validation Framework &bull; AdventureWorks DSPy Demo &bull; {ts_str}
  </footer>
</div>
</body>
</html>"""

    # Write files
    if output_path is None:
        SCORES_DIR.mkdir(parents=True, exist_ok=True)
        output_path = str(SCORES_DIR / f"validation_report_{ts_file}.html")

    with open(output_path, "w") as f:
        f.write(html)

    json_path = output_path.replace(".html", ".json")
    with open(json_path, "w") as f:
        json.dump(suite_results, f, indent=2, default=str)

    return html, output_path
