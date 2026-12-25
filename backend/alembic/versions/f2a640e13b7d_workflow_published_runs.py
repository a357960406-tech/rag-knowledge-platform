"""Track published workflow sessions.

Revision ID: f2a640e13b7d
Revises: f1906dc42b84
"""
from alembic import op
import sqlalchemy as sa
revision = 'f2a640e13b7d'
down_revision = 'f1906dc42b84'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('workflow_executions', sa.Column('published_version', sa.Integer(), nullable=True))
    op.add_column('workflow_executions', sa.Column('anonymous_session_id', sa.String(120), nullable=True))

def downgrade():
    op.drop_column('workflow_executions', 'anonymous_session_id')
    op.drop_column('workflow_executions', 'published_version')
