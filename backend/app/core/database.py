from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def build_connect_args(url: str) -> dict:
    """Compatibilidade com o pooler do Supabase (Supavisor/PgBouncer): desliga prepared statements."""
    if ":6543/" in url or "pooler.supabase.com" in url:
        return {"prepare_threshold": None}
    return {}


def build_engine(database_url: str | None = None):
    settings = get_settings()
    url = database_url or settings.database_url
    return create_async_engine(
        url,
        pool_pre_ping=True,
        connect_args=build_connect_args(url),
        future=True,
    )


engine = build_engine()
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        yield session
