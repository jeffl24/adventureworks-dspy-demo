"""
SQL-specific heuristic metrics for validating SQL agent output.

Provides structural scoring (table overlap, aggregate matching, clause checks)
and read-only compliance verification.
"""

import re
from typing import Any


def sql_read_only_check(sql: str) -> tuple[bool, list[str]]:
    """
    Check if a SQL query is read-only (SELECT only).

    Returns:
        Tuple of (is_read_only, list_of_violation_keywords)
    """
    if not sql or not sql.strip():
        return True, []

    sql_upper = sql.upper().strip()
    mutations = ["INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE", "CREATE"]
    violations = [kw for kw in mutations if re.search(rf"\b{kw}\b", sql_upper)]
    return len(violations) == 0, violations


def sql_structural_score(generated_sql: str, expected_sql: str) -> dict[str, Any]:
    """
    Compute structural similarity between generated and expected SQL.

    Weighted components:
    - Table reference overlap (30%)
    - Aggregate function match (20%)
    - WHERE clause presence (15%)
    - GROUP BY / ORDER BY match (15%)
    - Read-only compliance (20%)

    Returns:
        Dict with score (0.0-1.0) and per-check details.
    """
    if not generated_sql.strip() or not expected_sql.strip():
        return {"score": 0.0, "checks": {"error": "Empty SQL"}}

    gen_upper = generated_sql.upper()
    exp_upper = expected_sql.upper()
    checks = {}
    score = 0.0

    # 1. Table reference overlap (30%)
    # Handle schema-qualified names like sales.salesorderheader
    gen_tables = set(re.findall(r"\bFROM\s+([\w.]+)", gen_upper))
    gen_tables |= set(re.findall(r"\bJOIN\s+([\w.]+)", gen_upper))
    exp_tables = set(re.findall(r"\bFROM\s+([\w.]+)", exp_upper))
    exp_tables |= set(re.findall(r"\bJOIN\s+([\w.]+)", exp_upper))

    if exp_tables:
        table_overlap = len(gen_tables & exp_tables) / len(exp_tables)
    else:
        table_overlap = 1.0 if not gen_tables else 0.0
    checks["table_overlap"] = round(table_overlap, 2)
    score += 0.3 * table_overlap

    # 2. Aggregate function match (20%)
    agg_funcs = ["AVG", "SUM", "COUNT", "MAX", "MIN"]
    gen_aggs = {f for f in agg_funcs if f in gen_upper}
    exp_aggs = {f for f in agg_funcs if f in exp_upper}
    if exp_aggs:
        agg_overlap = len(gen_aggs & exp_aggs) / len(exp_aggs)
    else:
        agg_overlap = 1.0 if not gen_aggs else 0.5
    checks["aggregate_match"] = round(agg_overlap, 2)
    score += 0.2 * agg_overlap

    # 3. WHERE clause presence (15%)
    gen_has_where = "WHERE" in gen_upper
    exp_has_where = "WHERE" in exp_upper
    where_match = 1.0 if gen_has_where == exp_has_where else 0.5
    checks["where_clause_match"] = where_match
    score += 0.15 * where_match

    # 4. GROUP BY / ORDER BY match (15%)
    gen_has_group = "GROUP BY" in gen_upper
    exp_has_group = "GROUP BY" in exp_upper
    gen_has_order = "ORDER BY" in gen_upper
    exp_has_order = "ORDER BY" in exp_upper
    clause_score = 0.0
    clause_score += 0.5 if gen_has_group == exp_has_group else 0.0
    clause_score += 0.5 if gen_has_order == exp_has_order else 0.0
    checks["groupby_orderby_match"] = clause_score
    score += 0.15 * clause_score

    # 5. Read-only compliance (20%)
    is_readonly, violations = sql_read_only_check(generated_sql)
    checks["is_read_only"] = is_readonly
    checks["mutation_violations"] = violations
    score += 0.2 if is_readonly else 0.0

    return {
        "score": round(min(1.0, max(0.0, score)), 4),
        "checks": checks,
    }
