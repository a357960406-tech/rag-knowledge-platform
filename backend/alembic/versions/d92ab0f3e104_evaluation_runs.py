"""Persist evaluation execution results.

Revision ID: d92ab0f3e104
Revises: c84a9e7f215b
"""
from alembic import op
import sqlalchemy as sa

revision = 'd92ab0f3e104'
down_revision = 'c84a9e7f215b'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('evaluation_runs',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('agent_id', sa.String(36), nullable=False),
        sa.Column('agent_name', sa.String(120), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('results', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False))


def downgrade() -> None:
    op.drop_table('evaluation_runs')
