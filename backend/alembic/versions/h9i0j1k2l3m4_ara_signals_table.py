"""Add ara_signals table

Revision ID: h9i0j1k2l3m4
Revises: g7h8i9j0k1l2
Create Date: 2026-04-24
"""
from alembic import op
import sqlalchemy as sa

revision = 'h9i0j1k2l3m4'
down_revision = 'g7h8i9j0k1l2'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'ara_signals',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('stock_id', sa.Integer(), sa.ForeignKey('stocks.id'), nullable=False),
        sa.Column('ticker', sa.String(10), nullable=False),
        sa.Column('scan_date', sa.Date(), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('total_score', sa.Integer(), nullable=False),
        sa.Column('confidence', sa.String(10), nullable=False),
        sa.Column('score_momentum', sa.Integer(), nullable=True),
        sa.Column('score_volume', sa.Integer(), nullable=True),
        sa.Column('score_smart_money', sa.Integer(), nullable=True),
        sa.Column('score_technical', sa.Integer(), nullable=True),
        sa.Column('close', sa.Float(), nullable=False),
        sa.Column('today_gain_pct', sa.Float(), nullable=True),
        sa.Column('ara_limit_pct', sa.Float(), nullable=True),
        sa.Column('ara_price', sa.Float(), nullable=True),
        sa.Column('volume_ratio', sa.Float(), nullable=True),
        sa.Column('asing_streak', sa.Integer(), nullable=True),
        sa.Column('has_prepump', sa.Boolean(), default=False),
        sa.Column('consecutive_up_days', sa.Integer(), nullable=True),
        sa.Column('broke_20d_high', sa.Boolean(), nullable=True),
        sa.Column('pct_from_52w_high', sa.Float(), nullable=True),
        sa.Column('stretch_3d', sa.Float(), nullable=True),
    )
    op.create_unique_constraint('uq_ara_signals_ticker_date', 'ara_signals', ['ticker', 'scan_date'])
    op.create_index('ix_ara_signals_scan_date', 'ara_signals', ['scan_date'])
    op.create_index('ix_ara_signals_ticker_date', 'ara_signals', ['ticker', 'scan_date'])
    op.create_index('ix_ara_signals_stock_id', 'ara_signals', ['stock_id'])


def downgrade():
    op.drop_table('ara_signals')
