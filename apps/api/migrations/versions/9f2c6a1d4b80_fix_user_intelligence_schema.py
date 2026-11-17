
"""Fix user intelligence snapshot schema.

Revision ID: 9f2c6a1d4b80
Revises: 74b3fca32100
"""

from alembic import op
import sqlalchemy as sa


revision = "9f2c6a1d4b80"
down_revision = "74b3fca32100"
branch_labels = None
depends_on = None


def upgrade():
    # Keep only the latest snapshot for each user.
    # This is necessary before making user_id unique.
    op.execute(
        """
        DELETE FROM user_intelligence older
        USING user_intelligence newer
        WHERE older.user_id = newer.user_id
          AND (
              older.generated_at < newer.generated_at
              OR (
                  older.generated_at = newer.generated_at
                  AND older.id < newer.id
              )
          )
        """
    )

    # Add fields required by the current SQLAlchemy model.
    op.add_column(
        "user_intelligence",
        sa.Column(
            "state_version",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )

    op.add_column(
        "user_intelligence",
        sa.Column(
            "methodology_version",
            sa.String(length=40),
            nullable=False,
            server_default="2.0.0",
        ),
    )

    # Remove the old non-unique user_id index.
    op.drop_index(
        "ix_user_intelligence_user_id",
        table_name="user_intelligence",
    )

    # Replace the old id primary key with user_id.
    op.drop_constraint(
        "user_intelligence_pkey",
        "user_intelligence",
        type_="primary",
    )

    op.drop_column("user_intelligence", "id")

    op.create_primary_key(
        "user_intelligence_pkey",
        "user_intelligence",
        ["user_id"],
    )

    # The defaults above are for existing rows during migration.
    # The application model supplies defaults for new rows.
    op.alter_column(
        "user_intelligence",
        "state_version",
        server_default=None,
    )

    op.alter_column(
        "user_intelligence",
        "methodology_version",
        server_default=None,
    )

    # Create the history table used for per-event idempotency
    # and tracking intelligence snapshot versions.
    op.create_table(
        "intelligence_history",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column(
            "trigger_event_id",
            sa.String(length=64),
            nullable=False,
        ),
        sa.Column("previous_state", sa.JSON(), nullable=False),
        sa.Column("new_state", sa.JSON(), nullable=False),
        sa.Column("events_processed", sa.Integer(), nullable=False),
        sa.Column(
            "methodology_version",
            sa.String(length=40),
            nullable=False,
        ),
        sa.Column("state_version", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["trigger_event_id"],
            ["exposure_events.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "trigger_event_id",
            name="uq_intelligence_history_trigger_event",
        ),
    )

    op.create_index(
        "ix_intelligence_history_user_id",
        "intelligence_history",
        ["user_id"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        "ix_intelligence_history_user_id",
        table_name="intelligence_history",
    )
    op.drop_table("intelligence_history")

    # Restore the previous id-based primary key.
    op.drop_constraint(
        "user_intelligence_pkey",
        "user_intelligence",
        type_="primary",
    )

    op.add_column(
        "user_intelligence",
        sa.Column("id", sa.String(length=64), nullable=True),
    )

    op.execute(
        """
        UPDATE user_intelligence
        SET id = gen_random_uuid()::text
        WHERE id IS NULL
        """
    )

    op.alter_column(
        "user_intelligence",
        "id",
        nullable=False,
    )

    op.create_primary_key(
        "user_intelligence_pkey",
        "user_intelligence",
        ["id"],
    )

    op.create_index(
        "ix_user_intelligence_user_id",
        "user_intelligence",
        ["user_id"],
        unique=False,
    )

    op.drop_column(
        "user_intelligence",
        "state_version",
    )

    op.drop_column(
        "user_intelligence",
        "methodology_version",
    )
