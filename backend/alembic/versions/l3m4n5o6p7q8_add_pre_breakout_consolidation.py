"""add pre_breakout_consolidation column to buy_signals

Revision ID: l3m4n5o6p7q8
Revises: k2l3m4n5o6p7
Create Date: 2026-07-28
"""
from alembic import op
import sqlalchemy as sa

revision = 'l3m4n5o6p7q8'
down_revision = 'k2l3m4n5o6p7'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'buy_signals',
        sa.Column('pre_breakout_consolidation', sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    op.drop_column('buy_signals', 'pre_breakout_consolidation')
