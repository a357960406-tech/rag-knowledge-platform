"""add conversation agents

Revision ID: 2b7d6e4f1c20
Revises: 9c0692cd4637
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "2b7d6e4f1c20"
down_revision: Union[str, None] = "9c0692cd4637"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "conversation_agents",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("system_prompt", sa.Text(), nullable=False),
        sa.Column("knowledge_base_ids", sa.JSON(), nullable=False),
        sa.Column("llm_model_config_id", sa.String(length=36), nullable=True),
        sa.Column("rerank_model_config_id", sa.String(length=36), nullable=True),
        sa.Column("recall_count", sa.Integer(), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.Column("use_rerank", sa.Boolean(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["llm_model_config_id"], ["model_configs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["rerank_model_config_id"], ["model_configs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conversation_agents_name", "conversation_agents", ["name"], unique=True)
    with op.batch_alter_table("conversations") as batch_op:
        batch_op.add_column(sa.Column("agent_id", sa.String(length=36), nullable=True))
        batch_op.create_index("ix_conversations_agent_id", ["agent_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_conversations_agent_id", "conversation_agents", ["agent_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("conversations") as batch_op:
        batch_op.drop_constraint("fk_conversations_agent_id", type_="foreignkey")
        batch_op.drop_index("ix_conversations_agent_id")
        batch_op.drop_column("agent_id")
    op.drop_index("ix_conversation_agents_name", table_name="conversation_agents")
    op.drop_table("conversation_agents")
