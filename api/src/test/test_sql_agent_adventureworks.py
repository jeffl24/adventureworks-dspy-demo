"""
Smoke tests for the SQL agent's AdventureWorks wiring.

These tests don't reach out to Gemini or Postgres. They load the committed
`config/sql-agent-config.json`, drive the config loader, and assert the
SQL agent is actually pointed at the AdventureWorks sales schema — i.e.
that `sales.salesorderheader` shows up in the allow-list and the signature
factory renders a docstring that references it. This is the cheapest way
to catch config drift before the plumbing (prompt assembly, schema
fetching, execution) is exercised end-to-end.
"""

import os
from pathlib import Path

import pytest

from src.agents.sql_agent.config import (
    SQLAgentConfigLoader,
    UseCaseConfig,
)
from src.agents.sql_agent.signatures import SQLSignatureFactory


PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = str(PROJECT_ROOT / "config" / "sql-agent-config.json")


@pytest.fixture
def sql_agent_config():
    """Load the committed AdventureWorks SQL agent config.

    The config references `data/domain-knowledge.md` as a repo-root-relative
    path, so we chdir to the project root for the duration of the fixture.
    """
    prev_cwd = os.getcwd()
    os.chdir(PROJECT_ROOT)
    try:
        # The shipped `databases.primary` entry only carries name/type/enabled
        # — the real connection string comes from the runtime env. For this
        # unit test we inject a fake local DSN so the loader can populate
        # DatabaseConfig without needing SQL_AGENT_DB_* env vars to be set.
        loader = SQLAgentConfigLoader(
            config_path=CONFIG_PATH,
            connection_string=(
                "postgresql+asyncpg://postgres:postgres@localhost:5432/adventureworks"
            ),
        )
        yield loader.load_config()
    finally:
        os.chdir(prev_cwd)


def test_sql_agent_use_case_is_adventureworks(sql_agent_config):
    """The shipped config selects the AdventureWorks sales use case."""
    assert sql_agent_config.use_case == "adventureworks_sales"
    assert "adventureworks_sales" in sql_agent_config.use_cases


def test_sql_agent_table_filter_includes_salesorderheader(sql_agent_config):
    """`sales.salesorderheader` must be on the allow-list.

    The planner's "total sales by year" path walks the order-line spine
    (`salesorderheader` join `salesorderdetail`), so if `salesorderheader`
    is missing the whole SQL agent is dead on arrival.
    """
    use_case: UseCaseConfig = sql_agent_config.use_cases["adventureworks_sales"]
    table_filtering = use_case.table_filtering or {}

    include_patterns = table_filtering.get("includePatterns") or []
    assert include_patterns, "SQL agent config must declare an allow-list of tables"
    assert "sales.salesorderheader" in include_patterns
    assert "sales.salesorderdetail" in include_patterns


def test_sql_agent_signature_mentions_adventureworks_tables(sql_agent_config):
    """The generated DSPy signature docstring should reference AdventureWorks.

    We don't instantiate an LM — we just render the signature class and
    confirm its docstring carries the AdventureWorks-specific primary
    sources and canonical sales table.
    """
    use_case: UseCaseConfig = sql_agent_config.use_cases["adventureworks_sales"]
    signature_cls = SQLSignatureFactory.create_sql_query_signature(use_case)

    docstring = signature_cls.__doc__ or ""
    assert docstring, "signature must have a docstring"
    # Case-insensitive to allow the use-case `description` to use any casing.
    assert "salesorderheader" in docstring.lower()


def test_sql_agent_primary_data_sources_are_sales_scoped(sql_agent_config):
    """The use case's primary data sources should be the AW sales tables."""
    use_case: UseCaseConfig = sql_agent_config.use_cases["adventureworks_sales"]
    joined = " ".join(use_case.primary_data_sources).lower()
    assert "sales" in joined
