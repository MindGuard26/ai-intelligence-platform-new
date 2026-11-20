import socket

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from apps.api.app.core.config import settings


# Resolve the Neon hostname to IPv4.
url = make_url(settings.database_url)

ipv4_addresses = socket.getaddrinfo(
    url.host,
    url.port or 5432,
    socket.AF_INET,
    socket.SOCK_STREAM,
)

if not ipv4_addresses:
    raise RuntimeError(f"No IPv4 address found for database host: {url.host}")

database_ipv4 = ipv4_addresses[0][4][0]

print(f"Database IPv4 selected: {database_ipv4}", flush=True)


engine = create_async_engine(
    settings.database_url,
    poolclass=NullPool,
    connect_args={
        "hostaddr": database_ipv4,
        "connect_timeout": 10,
    },
)

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_session():
    async with SessionLocal() as session:
        yield session