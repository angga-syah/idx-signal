"""Add score_broksum and combo_bonus to ara_signals

Revision ID: i0j1k2l3m4n5
Revises: h9i0j1k2l3m4
Create Date: 2026-04-25
"""
from alembic import op
import sqlalchemy as sa

revision = 'i0j1k2l3m4n5'
down_revision = 'h9i0j1k2l3m4'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('ara_signals', sa.Column('score_broksum', sa.Integer(), nullable=True))
    op.add_column('ara_signals', sa.Column('combo_bonus', sa.Integer(), nullable=True, server_default='0'))
    op.add_column('ara_signals', sa.Column('broksum_hhi', sa.Float(), nullable=True))
    op.add_column('ara_signals', sa.Column('pattern_a_active', sa.Boolean(), nullable=True))
    op.add_column('ara_signals', sa.Column('days_since_ara', sa.Integer(), nullable=True))


def downgrade():
    op.drop_column('ara_signals', 'score_broksum')
    op.drop_column('ara_signals', 'combo_bonus')
    op.drop_column('ara_signals', 'broksum_hhi')
    op.drop_column('ara_signals', 'pattern_a_active')
    op.drop_column('ara_signals', 'days_since_ara')
