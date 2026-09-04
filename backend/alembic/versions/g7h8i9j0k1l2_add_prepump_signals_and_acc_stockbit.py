"""Add prepump_signals table and stockbit columns to accumulation_signals

Revision ID: g7h8i9j0k1l2
Revises: f6a7b8c9d0e1
Create Date: 2026-04-11

Changes:
  - ADD COLUMN accumulation_signals.stockbit_score  (FLOAT, nullable)
  - ADD COLUMN accumulation_signals.bandar_accdist  (VARCHAR(30), nullable)
  - CREATE TABLE prepump_signals
"""
from alembic import op
import sqlalchemy as sa

revision    = 'g7h8i9j0k1l2'
down_revision = 'f6a7b8c9d0e1'
branch_labels = None
depends_on    = None


def upgrade():
    # ── Accumulation signal: add Stockbit columns ─────────────────────────────
    op.add_column(
        'accumulation_signals',
        sa.Column('stockbit_score', sa.Float(), nullable=True),
    )
    op.add_column(
        'accumulation_signals',
        sa.Column('bandar_accdist', sa.String(30), nullable=True),
    )

    # ── Pre-pump signals table ────────────────────────────────────────────────
    op.create_table(
        'prepump_signals',
        sa.Column('id',           sa.Integer(),     nullable=False),
        sa.Column('stock_id',     sa.Integer(),     nullable=False),
        sa.Column('signal_date',  sa.Date(),        nullable=False),
        sa.Column('generated_at', sa.DateTime(),    server_default=sa.text('now()'), nullable=True),

        # Scoring
        sa.Column('total_score',  sa.Float(),       nullable=False, server_default='0'),
        sa.Column('confidence',   sa.String(20),    nullable=False, server_default='watch'),

        # Smart money
        sa.Column('asing_streak',          sa.Integer(), nullable=True),
        sa.Column('asing_net_value',       sa.Float(),   nullable=True),
        sa.Column('bandar_accdist',        sa.String(30), nullable=True),
        sa.Column('stockbit_score',        sa.Float(),   nullable=True),
        sa.Column('number_broker_buysell', sa.Integer(), nullable=True),

        # Price behaviour
        sa.Column('price_range_5d_pct',    sa.Float(),   nullable=True),
        sa.Column('volume_trend',          sa.String(20), nullable=True),
        sa.Column('above_ma20',            sa.Boolean(), server_default='false', nullable=True),
        sa.Column('atr_pct',               sa.Float(),   nullable=True),

        # Trade plan
        sa.Column('entry_price', sa.Float(), nullable=True),
        sa.Column('stop_loss',   sa.Float(), nullable=True),
        sa.Column('target_1',    sa.Float(), nullable=True),
        sa.Column('target_2',    sa.Float(), nullable=True),

        # Breakout tracking
        sa.Column('has_broken_out',  sa.Boolean(), server_default='false', nullable=True),
        sa.Column('breakout_date',   sa.Date(),    nullable=True),
        sa.Column('breakout_pct',    sa.Float(),   nullable=True),

        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('stock_id', 'signal_date', name='uq_prepump_stock_date'),
    )
    op.create_index('ix_prepump_date',       'prepump_signals', ['signal_date'])
    op.create_index('ix_prepump_stock_date', 'prepump_signals', ['stock_id', 'signal_date'])
    op.create_index('ix_prepump_stock_id',   'prepump_signals', ['stock_id'])


def downgrade():
    op.drop_table('prepump_signals')
    op.drop_column('accumulation_signals', 'bandar_accdist')
    op.drop_column('accumulation_signals', 'stockbit_score')
