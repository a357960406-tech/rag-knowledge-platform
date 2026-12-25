"""Persist published application snapshots.

Revision ID: e8cb1f764a12
Revises: d92ab0f3e104
"""
from alembic import op
import sqlalchemy as sa
revision = 'e8cb1f764a12'
down_revision = 'd92ab0f3e104'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('conversation_agents', sa.Column('published_version', sa.Integer(), nullable=True))
    op.add_column('conversations', sa.Column('published_version', sa.Integer(), nullable=True))
    op.create_table('application_versions',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('agent_id', sa.String(36), sa.ForeignKey('conversation_agents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('version_number', sa.Integer(), nullable=False),
        sa.Column('config', sa.JSON(), nullable=False),
        sa.Column('note', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('agent_id', 'version_number', name='uq_application_version'))
    op.create_index('ix_application_versions_agent_id', 'application_versions', ['agent_id'])


def downgrade():
    op.drop_index('ix_application_versions_agent_id', table_name='application_versions')
    op.drop_table('application_versions')
    op.drop_column('conversation_agents', 'published_version')
    op.drop_column('conversations', 'published_version')
