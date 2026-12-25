"""Store independent agent index snapshots.

Revision ID: 6e91c3aa1d12
Revises: 2b7d6e4f1c20
"""
from alembic import op
import sqlalchemy as sa

revision = "6e91c3aa1d12"
down_revision = "2b7d6e4f1c20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_indexes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("agent_id", sa.String(36), sa.ForeignKey("conversation_agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("chunks", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_indexes_agent_id", "agent_indexes", ["agent_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_agent_indexes_agent_id", table_name="agent_indexes")
    op.drop_table("agent_indexes")
