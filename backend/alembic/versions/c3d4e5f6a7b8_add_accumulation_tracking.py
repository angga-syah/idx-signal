"""add accumulation_tracking table

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-02-28
"""
from alembic import op
import sqlalchemy as sa


revision: str = 'c3d4e5f6a7b8'
down_revision = 'b2c3d4e5f6a7'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'accumulation_tracking',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('signal_id', sa.Integer(), nullable=False),
        sa.Column('tracking_day', sa.Integer(), nullable=False),
        sa.Column('target_date', sa.Date(), nullable=False),
        sa.Column('actual_date', sa.Date(), nullable=True),
        sa.Column('close_price', sa.Float(), nullable=True),
        sa.Column('high_since_signal', sa.Float(), nullable=True),
        sa.Column('low_since_signal', sa.Float(), nullable=True),
        sa.Column('price_change_pct', sa.Float(), nullable=True),
        sa.Column('hit_target', sa.Boolean(), nullable=True, default=False),
        sa.Column('hit_stop_loss', sa.Boolean(), nullable=True, default=False),
        sa.Column('is_filled', sa.Boolean(), nullable=True, default=False),
        sa.ForeignKeyConstraint(['signal_id'], ['accumulation_signals.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('signal_id', 'tracking_day', name='uq_acc_tracking_day'),
    )
    op.create_index('ix_accumulation_tracking_id', 'accumulation_tracking', ['id'])
    op.create_index('ix_accumulation_tracking_signal_id', 'accumulation_tracking', ['signal_id'])
    op.create_index('ix_accumulation_tracking_is_filled', 'accumulation_tracking', ['is_filled'])
    op.create_index('ix_acc_tracking_unfilled', 'accumulation_tracking', ['is_filled', 'target_date'])


def downgrade() -> None:
    op.drop_table('accumulation_tracking')
