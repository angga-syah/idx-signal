"""Rebuild broker_flows table and add bandar_detectors

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-04-11

Changes:
  - DROP + RECREATE broker_flows with new schema
    (add: ticker, side, total_lot, total_value, avg_price, broker_type, freq, source)
    (remove old: buy_lot/sell_lot columns — replaced by net_lot + side)
  - CREATE bandar_detectors table
"""
from alembic import op
import sqlalchemy as sa

revision = 'f6a7b8c9d0e1'
down_revision = 'e5f6a7b8c9d0'
branch_labels = None
depends_on = None


def upgrade():
    # ── Rebuild broker_flows ──────────────────────────────────────────────────
    op.drop_table('broker_flows')

    op.create_table(
        'broker_flows',
        sa.Column('id',          sa.Integer(),    nullable=False),
        sa.Column('stock_id',    sa.Integer(),    nullable=False),
        sa.Column('ticker',      sa.String(10),   nullable=False),
        sa.Column('date',        sa.Date(),       nullable=False),
        sa.Column('broker_code', sa.String(10),   nullable=False),
        sa.Column('side',        sa.String(4),    nullable=False, server_default='buy'),
        sa.Column('net_lot',     sa.BigInteger(), nullable=True),
        sa.Column('total_lot',   sa.BigInteger(), nullable=True),
        sa.Column('net_value',   sa.Float(),      nullable=True),
        sa.Column('total_value', sa.Float(),      nullable=True),
        sa.Column('avg_price',   sa.Float(),      nullable=True),
        sa.Column('broker_type', sa.String(20),   nullable=True),
        sa.Column('freq',        sa.Integer(),    nullable=True),
        sa.Column('source',      sa.String(20),   nullable=True, server_default='stockbit'),
        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('stock_id', 'date', 'broker_code', 'side',
                            name='uq_broker_flow_stock_date_broker_side'),
    )
    op.create_index('ix_broker_flow_stock_date',  'broker_flows', ['stock_id', 'date'])
    op.create_index('ix_broker_flow_date',        'broker_flows', ['date'])
    op.create_index('ix_broker_flow_broker_date', 'broker_flows', ['broker_code', 'date'])
    op.create_index('ix_broker_flow_ticker_date', 'broker_flows', ['ticker', 'date'])

    # ── Create bandar_detectors ───────────────────────────────────────────────
    op.create_table(
        'bandar_detectors',
        sa.Column('id',                     sa.Integer(),  nullable=False),
        sa.Column('stock_id',               sa.Integer(),  nullable=False),
        sa.Column('ticker',                 sa.String(10), nullable=False),
        sa.Column('date',                   sa.Date(),     nullable=False),
        sa.Column('accdist',                sa.String(30), nullable=True),
        sa.Column('number_broker_buysell',  sa.Integer(),  nullable=True),
        sa.Column('total_buyer',            sa.Integer(),  nullable=True),
        sa.Column('total_seller',           sa.Integer(),  nullable=True),
        sa.Column('average_price',          sa.Float(),    nullable=True),
        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('stock_id', 'date', name='uq_bandar_detector_stock_date'),
    )
    op.create_index('ix_bandar_detector_stock_date',  'bandar_detectors', ['stock_id', 'date'])
    op.create_index('ix_bandar_detector_date',        'bandar_detectors', ['date'])
    op.create_index('ix_bandar_detector_ticker_date', 'bandar_detectors', ['ticker', 'date'])


def downgrade():
    op.drop_table('bandar_detectors')
    op.drop_table('broker_flows')
