"""SEO: свои заголовок и описание у объектов и услуг

Revision ID: 8c3e7a1d2f60
Revises: 5b1f0c2a9d47
Create Date: 2026-12-11
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8c3e7a1d2f60"
down_revision: str | None = "5b1f0c2a9d47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("projects", "services")


def upgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("seo_title", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
            batch.add_column(sa.Column("seo_description", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))


def downgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_column("seo_description")
            batch.drop_column("seo_title")
