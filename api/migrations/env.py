import asyncio
import os
from urllib.parse import quote_plus

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from src.db.models import *
from src.db.knowledge_models import *
from src.db.user_session.model import *
from src.db.user_session.chat_history_model import *

load_dotenv()


# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
target_metadata = SQLModel.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def get_database_url() -> str:
    """
    Build the database URL from environment variables.

    Supports two modes:
    1. Component-based: Use POSTGRES_* variables (recommended for passwords with special chars)
    2. Direct URL: Use APP_DB_CONNECTION_STRING (must be pre-encoded)

    For local development, set:
        POSTGRES_HOST=localhost
        POSTGRES_PORT=54320
        POSTGRES_USER=postgres
        POSTGRES_PASSWORD=G@nd@lf123!
        POSTGRES_DB=postgres
    """
    # Check if component variables are set
    postgres_host = os.getenv("POSTGRES_HOST")
    postgres_password = os.getenv("POSTGRES_PASSWORD")

    if postgres_host and postgres_password:
        # Build URL from components with proper encoding
        user = os.getenv("POSTGRES_USER", "postgres")
        password = quote_plus(postgres_password)  # URL-encode special characters
        host = postgres_host
        port = os.getenv("POSTGRES_PORT", "5432")
        database = os.getenv("POSTGRES_DB", "postgres")

        return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{database}"

    # Fall back to direct connection string
    conn_string = os.getenv("APP_DB_CONNECTION_STRING")
    if conn_string is None:
        raise ValueError(
            "Database connection not configured. Set either:\n"
            "  1. POSTGRES_HOST + POSTGRES_PASSWORD (recommended), or\n"
            "  2. APP_DB_CONNECTION_STRING (URL-encoded)"
        )
    return conn_string


# Get database URL and set it in config
# Note: We pass the URL directly to engine creation to avoid ConfigParser % interpolation issues
database_url = get_database_url()


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection, target_metadata=target_metadata, compare_type=True
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations(connectable: AsyncEngine) -> None:
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    from sqlalchemy.ext.asyncio import create_async_engine

    connectable = context.config.attributes.get("connection", None)
    if connectable is None:
        # Create engine directly from URL to avoid ConfigParser % interpolation issues
        connectable = create_async_engine(
            database_url,
            poolclass=pool.NullPool,
            future=True,
        )

    if isinstance(connectable, AsyncEngine):
        asyncio.run(run_async_migrations(connectable))
    else:
        do_run_migrations(connectable)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
