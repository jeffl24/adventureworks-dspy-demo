import json
import logging
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from src.app_config.environment import APP_DB_CONNECTION_STRING
from src.utilities.config_loader import load_json_config

from .models import Role, User, create_role_if_not_exists, create_user_if_not_exists


# Storing the conn string as env var for Alembic to find it
os.environ["APP_DB_CONNECTION_STRING"] = APP_DB_CONNECTION_STRING

# Create engine with proper connection pool configuration
engine = create_async_engine(
    APP_DB_CONNECTION_STRING,
    future=True,
    # Connection pool settings to handle connection timeouts
    pool_size=10,  # Number of connections to maintain in pool
    max_overflow=20,  # Additional connections beyond pool_size
    pool_pre_ping=True,  # Validate connections before use
    pool_recycle=3600,  # Recycle connections every hour (3600 seconds)
    pool_timeout=30,  # Timeout when getting connection from pool
    # Additional settings for robustness
    connect_args={
        "server_settings": {
            "application_name": "agent_api",
        }
    },
)

# Create sessionmaker once at module level for efficiency
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

alembic_cfg = Config("./alembic.ini")
logger = logging.getLogger(__name__)


async def apply_migrations_async() -> None:
    """Wraps migration creation function with an async wrapper"""

    async with engine.begin() as conn:
        await conn.run_sync(apply_migrations)


def apply_migrations(connection: Connection) -> None:
    """Applies DB migrations according to migrations/versions files"""

    alembic_cfg.attributes["connection"] = connection
    try:
        # Try upgrading to head first
        command.upgrade(alembic_cfg, "head")
    except Exception as e:
        error_str = str(e).lower()
        # If multiple heads exist, upgrade each head separately
        if "multiple_heads" in error_str or "multiple head revisions" in error_str:
            logger.warning("Multiple migration heads detected, upgrading each head separately")
            from alembic.script import ScriptDirectory
            script = ScriptDirectory.from_config(alembic_cfg)
            heads = script.get_revisions("heads")
            for head in heads:
                logger.info(f"Upgrading to head: {head.revision}")
                try:
                    command.upgrade(alembic_cfg, head.revision)
                except Exception as head_error:
                    # If migration already applied, skip it
                    if "already at" in str(head_error).lower() or "overlaps" in str(head_error).lower():
                        logger.info(f"Migration {head.revision} already applied, skipping")
                    else:
                        raise
        elif "overlaps" in error_str or "already at" in error_str:
            # Migration already applied, this is fine
            logger.info("Migrations already applied, skipping")
        else:
            raise

    logger.info("Finished applying migrations")


async def get_async_session() -> AsyncSession:
    """Creates an async database session with proper lifecycle management"""

    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def seed_db(seed_file: str | Path = "db-seed.json") -> None:
    """
    seed the database with data from seed file
    @param seed_file: path to the json seed file (local or s3://bucket/key), defaults to "db-seed.json"
    @return: None
    """
    logger.info(f"Seeding database using file: {seed_file}")

    seed_data = load_json_config(seed_file)

    # Use the module-level sessionmaker
    async with AsyncSessionLocal() as session:
        # Create roles
        roles = seed_data["roles"]
        db_roles = []
        for role in roles:
            db_role = Role(name=role["name"], token_quota=role["token_quota"])
            db_role = await create_role_if_not_exists(
                session, db_role, should_commit=False
            )
            db_roles.append(db_role)

        # Commit roles first because we need the admin role db id to set up admins
        await session.commit()

        # Find the admin role db id
        admin_roles_found: list[Role] = list(
            filter(lambda r: r.name == "admin", db_roles)
        )
        if admin_roles_found == 0:
            raise ValueError("Could not find an admin role. Seeding failed")
        admin_role_id = admin_roles_found[0].id

        # Create admin users
        for admin_user in seed_data["admins"]:
            db_user = User(username=admin_user, role_id=admin_role_id)
            await create_user_if_not_exists(session, db_user, should_commit=False)

        # Commit users
        await session.commit()
        await session.close()
