"""add ai_daily_analysis table

Revision ID: j1k2l3m4n5o6
Revises: i0j1k2l3m4n5
Create Date: 2026-04-26
"""
from alembic import op
import sqlalchemy as sa

revision = 'j1k2l3m4n5o6'
down_revision = 'i0j1k2l3m4n5'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'ai_daily_analysis',
        sa.Column('id',               sa.Integer(),     primary_key=True),
        sa.Column('date',             sa.Date(),        nullable=False, unique=True, index=True),
        sa.Column('generated_at',     sa.DateTime(),    server_default=sa.text('now()')),
        sa.Column('model_used',       sa.String(100),   nullable=True),
        sa.Column('candidates_count', sa.Integer(),     nullable=True),
        sa.Column('prepump_count',    sa.Integer(),     nullable=True),
        sa.Column('ara_count',        sa.Integer(),     nullable=True),
        sa.Column('acc_count',        sa.Integer(),     nullable=True),
        sa.Column('market_view',      sa.Text(),        nullable=True),
        sa.Column('top_picks',        sa.Text(),        nullable=True),
        sa.Column('watch_list',       sa.Text(),        nullable=True),
        sa.Column('avoid_list',       sa.Text(),        nullable=True),
        sa.Column('key_risks',        sa.Text(),        nullable=True),
        sa.Column('confidence',       sa.String(20),    nullable=True),
        sa.Column('tokens_input',     sa.Integer(),     nullable=True),
        sa.Column('tokens_output',    sa.Integer(),     nullable=True),
        sa.Column('cost_usd',         sa.Float(),       nullable=True),
        sa.Column('raw_response',     sa.Text(),        nullable=True),
        sa.Column('error',            sa.Text(),        nullable=True),
    )


def downgrade():
    op.drop_table('ai_daily_analysis')
