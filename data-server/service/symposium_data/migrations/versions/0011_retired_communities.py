"""Retired community names: a deleted community's name is never used again.

A community is identified by its name, and everything keyed by the community (the change
feed's cursors, a client's copy of the record, a link into the community) keeps meaning that
one community only while the name is never given to another. Deleting a community records its
name here; creating or importing a community refuses a name recorded here, ignoring case.

Revision ID: 0011
Revises: 0010
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        """
        CREATE TABLE retired_communities (
            name    text PRIMARY KEY,
            retired timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX retired_communities_name_ci ON retired_communities (lower(name))"
    )


def downgrade():
    raise RuntimeError("0011 retires community names for good and cannot be reversed")
