"""Persist per-chunk embedding cache.

Revision ID: c84a9e7f215b
Revises: b7f24d1a6e09
"""
from alembic import op
import sqlalchemy as sa

revision = 'c84a9e7f215b'
down_revision = 'b7f24d1a6e09'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('chunks', sa.Column('embedding', sa.JSON(), nullable=True))
    op.add_column('chunks', sa.Column('embedding_signature', sa.String(64), nullable=True))
    op.add_column('chunks', sa.Column('embedding_content_hash', sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column('chunks', 'embedding_content_hash')
    op.drop_column('chunks', 'embedding_signature')
    op.drop_column('chunks', 'embedding')
