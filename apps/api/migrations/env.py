from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from apps.api.app.core.config import settings
from apps.api.app.models import Base

config = context.config

if config.config_file_name:
    fileConfig(config.config_file_name)

if not settings.direct_database_url:
    raise RuntimeError(
        "DIRECT_DATABASE_URL is required for migrations."
    )

target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(
        url=settings.direct_database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = create_engine(
        settings.direct_database_url,
        poolclass=pool.NullPool,
    )

    try:
        with connectable.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
                compare_server_default=True,
            )

            with context.begin_transaction():
                context.run_migrations()
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()