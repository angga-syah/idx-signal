"""Add intraday scoring columns to live_signal_logs

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-04-10

"""
from alembic import op
import sqlalchemy as sa

revision = 'd4e5f6a7b8c9'
down_revision = 'c3d4e5f6a7b8'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('live_signal_logs', sa.Column('score_intraday',    sa.Float(), nullable=True))
    op.add_column('live_signal_logs', sa.Column('score_smart_money', sa.Float(), nullable=True))
    op.add_column('live_signal_logs', sa.Column('ihsg_regime',       sa.String(20), nullable=True))


def downgrade() -> None:
    op.drop_column('live_signal_logs', 'ihsg_regime')
    op.drop_column('live_signal_logs', 'score_smart_money')
    op.drop_column('live_signal_logs', 'score_intraday')
