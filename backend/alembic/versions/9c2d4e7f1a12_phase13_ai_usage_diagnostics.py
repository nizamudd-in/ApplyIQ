"""phase13 ai usage diagnostics

Revision ID: 9c2d4e7f1a12
Revises: 40b6bf3b2157
Create Date: 2026-12-16 17:35:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "9c2d4e7f1a12"
down_revision: Union[str, Sequence[str], None] = "40b6bf3b2157"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "ai_usage_logs",
        sa.Column("configured_model", sa.String(length=160), server_default="", nullable=False),
    )
    op.add_column(
        "ai_usage_logs",
        sa.Column("actual_model", sa.String(length=160), server_default="", nullable=False),
    )
    op.add_column("ai_usage_logs", sa.Column("http_status", sa.Integer(), nullable=True))
    op.add_column(
        "ai_usage_logs",
        sa.Column("provider_error_code", sa.String(length=80), server_default="", nullable=False),
    )
    op.add_column(
        "ai_usage_logs",
        sa.Column(
            "provider_error_message", sa.String(length=500), server_default="", nullable=False
        ),
    )
    op.add_column(
        "ai_usage_logs",
        sa.Column("request_id", sa.String(length=120), server_default="", nullable=False),
    )
    op.add_column(
        "ai_usage_logs",
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "ai_usage_logs",
        sa.Column("fallback_used", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "ai_usage_logs",
        sa.Column("error_category", sa.String(length=64), server_default="", nullable=False),
    )


def downgrade() -> None:
    for col in (
        "error_category",
        "fallback_used",
        "retry_count",
        "request_id",
        "provider_error_message",
        "provider_error_code",
        "http_status",
        "actual_model",
        "configured_model",
    ):
        op.drop_column("ai_usage_logs", col)
