"""Persist application scenario and settings; preserve legacy local profiles.

Revision ID: b7f24d1a6e09
Revises: 7fa2e9c08112
"""
from alembic import op
import sqlalchemy as sa

revision = 'b7f24d1a6e09'
down_revision = '7fa2e9c08112'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('conversation_agents', sa.Column('application_type', sa.String(32), nullable=True))
    op.add_column('conversation_agents', sa.Column('application_settings', sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column('conversation_agents', 'application_settings')
    op.drop_column('conversation_agents', 'application_type')
