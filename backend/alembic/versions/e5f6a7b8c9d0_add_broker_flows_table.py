"""Add broker_flows table

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-04-10

"""
from alembic import op
import sqlalchemy as sa

revision = 'e5f6a7b8c9d0'
down_revision = 'd4e5f6a7b8c9'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'broker_flows',
        sa.Column('id',          sa.Integer(),    nullable=False),
        sa.Column('stock_id',    sa.Integer(),    nullable=False),
        sa.Column('date',        sa.Date(),       nullable=False),
        sa.Column('broker_code', sa.String(10),   nullable=False),
        sa.Column('buy_lot',     sa.BigInteger(), nullable=True),
        sa.Column('sell_lot',    sa.BigInteger(), nullable=True),
        sa.Column('net_lot',     sa.BigInteger(), nullable=True),
        sa.Column('buy_value',   sa.Float(),      nullable=True),
        sa.Column('sell_value',  sa.Float(),      nullable=True),
        sa.Column('net_value',   sa.Float(),      nullable=True),
        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_broker_flow_stock_date',  'broker_flows', ['stock_id', 'date'])
    op.create_index('ix_broker_flow_date',        'broker_flows', ['date'])
    op.create_index('ix_broker_flow_broker_date', 'broker_flows', ['broker_code', 'date'])
    op.create_unique_constraint(
        'uq_broker_flow_stock_date_broker',
        'broker_flows',
        ['stock_id', 'date', 'broker_code'],
    )


def downgrade():
    op.drop_table('broker_flows')
