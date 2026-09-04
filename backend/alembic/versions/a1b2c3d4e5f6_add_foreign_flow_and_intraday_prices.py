"""add foreign_flows and intraday_prices tables

Revision ID: a1b2c3d4e5f6
Revises: 589198fd89ef
Create Date: 2026-02-27 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '589198fd89ef'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # foreign_flows table
    op.create_table(
        'foreign_flows',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('stock_id', sa.Integer(), sa.ForeignKey('stocks.id'), nullable=False),
        sa.Column('date', sa.Date(), nullable=False),
        sa.Column('foreign_buy', sa.BigInteger(), nullable=True),
        sa.Column('foreign_sell', sa.BigInteger(), nullable=True),
        sa.Column('net_foreign', sa.BigInteger(), nullable=True),
        sa.Column('volume', sa.BigInteger(), nullable=True),
        sa.Column('value', sa.Float(), nullable=True),
        sa.Column('frequency', sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('stock_id', 'date', name='uq_foreign_flow_stock_date'),
    )
    op.create_index('ix_foreign_flows_id', 'foreign_flows', ['id'])
    op.create_index('ix_foreign_flow_stock_date', 'foreign_flows', ['stock_id', 'date'])
    op.create_index('ix_foreign_flow_date', 'foreign_flows', ['date'])

    # intraday_prices table
    op.create_table(
        'intraday_prices',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('stock_id', sa.Integer(), sa.ForeignKey('stocks.id'), nullable=False),
        sa.Column('datetime_utc', sa.DateTime(timezone=False), nullable=False),
        sa.Column('open', sa.Float(), nullable=False),
        sa.Column('high', sa.Float(), nullable=False),
        sa.Column('low', sa.Float(), nullable=False),
        sa.Column('close', sa.Float(), nullable=False),
        sa.Column('volume', sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('stock_id', 'datetime_utc', name='uq_intraday_stock_dt'),
    )
    op.create_index('ix_intraday_prices_id', 'intraday_prices', ['id'])
    op.create_index('ix_intraday_stock_dt', 'intraday_prices', ['stock_id', 'datetime_utc'])


def downgrade() -> None:
    op.drop_index('ix_intraday_stock_dt', 'intraday_prices')
    op.drop_index('ix_intraday_prices_id', 'intraday_prices')
    op.drop_table('intraday_prices')

    op.drop_index('ix_foreign_flow_date', 'foreign_flows')
    op.drop_index('ix_foreign_flow_stock_date', 'foreign_flows')
    op.drop_index('ix_foreign_flows_id', 'foreign_flows')
    op.drop_table('foreign_flows')
