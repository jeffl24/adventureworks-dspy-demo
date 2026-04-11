"""add chat history table

Revision ID: add_chat_history_table
Revises: daa6fb715da9
Create Date: 2025-01-27 12:00:00.000000

Note: previously chained off a deleted `321630e1f8a3` revision (a report_job
migration removed before this repo was forked). Re-chained onto
`daa6fb715da9` (fact system tables) to restore a linear upgrade path.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'add_chat_history_table'
down_revision = 'daa6fb715da9'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'chathistory',
        sa.Column('session_id', sa.String(length=255), nullable=False),
        sa.Column('history', postgresql.JSON(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('ttl', sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint('session_id')
    )
    op.create_index('ix_chat_history_session_id', 'chathistory', ['session_id'], unique=False)
    op.create_index('ix_chat_history_created_at', 'chathistory', ['created_at'], unique=False)


def downgrade():
    op.drop_index('ix_chat_history_created_at', table_name='chathistory')
    op.drop_index('ix_chat_history_session_id', table_name='chathistory')
    op.drop_table('chathistory')

