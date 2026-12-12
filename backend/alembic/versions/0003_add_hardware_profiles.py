"""Add hardware profile columns and indexes to facts and feasibility_results.

Revision ID: 0003_add_hardware_profiles
Revises: 0002_add_machine_has_device
Create Date: 2026-12-12
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from alembic.util.exc import CommandError
import sqlalchemy as sa

revision: str = "0003_add_hardware_profiles"
down_revision: Union[str, Sequence[str], None] = "0002_add_machine_has_device"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "facts",
        sa.Column(
            "profile_key",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'default'"),
        ),
    )
    op.add_column(
        "facts",
        sa.Column(
            "profile_name",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'Default'"),
        ),
    )
    op.drop_index("uq_facts_one_published_requirement_per_track", table_name="facts")
    op.create_index(
        "uq_facts_one_published_requirement_per_track_profile",
        "facts",
        ["track_id", "key", "profile_key"],
        unique=True,
        postgresql_where=sa.text("status = 'published' AND key = 'hardware_requirement'"),
    )

    op.add_column(
        "feasibility_results",
        sa.Column(
            "profile_key",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'default'"),
        ),
    )
    op.add_column(
        "feasibility_results",
        sa.Column(
            "profile_name",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'Default'"),
        ),
    )
    op.create_index(
        "ix_feasibility_results_machine_track_profile",
        "feasibility_results",
        ["machine_id", "track_id", "profile_key"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    conflicts = bind.execute(
        sa.text(
            """
            SELECT track_id, COUNT(*) AS published_count
            FROM facts
            WHERE status = 'published' AND key = 'hardware_requirement'
            GROUP BY track_id
            HAVING COUNT(*) > 1
            """
        )
    ).fetchall()
    if conflicts:
        conflict_summary = ", ".join(
            f"track_id={row.track_id} ({row.published_count} published profiles)"
            for row in conflicts
        )
        raise CommandError(
            "Cannot downgrade 0003_add_hardware_profiles: one or more tracks have multiple "
            f"published hardware_requirement profiles ({conflict_summary}). "
            "Supersede or unpublish extra profiles manually before downgrading."
        )

    op.drop_index(
        "ix_feasibility_results_machine_track_profile",
        table_name="feasibility_results",
    )
    op.drop_column("feasibility_results", "profile_name")
    op.drop_column("feasibility_results", "profile_key")

    op.drop_index(
        "uq_facts_one_published_requirement_per_track_profile",
        table_name="facts",
    )
    op.create_index(
        "uq_facts_one_published_requirement_per_track",
        "facts",
        ["track_id", "key"],
        unique=True,
        postgresql_where=sa.text("status = 'published' AND key = 'hardware_requirement'"),
    )
    op.drop_column("facts", "profile_name")
    op.drop_column("facts", "profile_key")
