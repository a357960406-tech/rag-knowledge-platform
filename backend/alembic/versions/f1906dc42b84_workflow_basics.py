"""Persist workflow drafts and execution events.

Revision ID: f1906dc42b84
Revises: e8cb1f764a12
"""
from alembic import op
import sqlalchemy as sa
revision = 'f1906dc42b84'
down_revision = 'e8cb1f764a12'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('workflow_definitions', sa.Column('id', sa.String(36), primary_key=True), sa.Column('agent_id', sa.String(36), sa.ForeignKey('conversation_agents.id', ondelete='CASCADE'), nullable=False), sa.Column('graph', sa.JSON(), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False), sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_workflow_definitions_agent_id', 'workflow_definitions', ['agent_id'], unique=True)
    op.create_table('workflow_executions', sa.Column('id', sa.String(36), primary_key=True), sa.Column('agent_id', sa.String(36), nullable=False), sa.Column('status', sa.String(20), nullable=False), sa.Column('query', sa.Text(), nullable=False), sa.Column('output', sa.Text(), nullable=True), sa.Column('events', sa.JSON(), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False), sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_workflow_executions_agent_id', 'workflow_executions', ['agent_id'])


def downgrade():
    op.drop_index('ix_workflow_executions_agent_id', table_name='workflow_executions')
    op.drop_table('workflow_executions')
    op.drop_index('ix_workflow_definitions_agent_id', table_name='workflow_definitions')
    op.drop_table('workflow_definitions')
