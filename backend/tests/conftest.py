import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Define URL de banco de testes antes de importar a aplicacao
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5432/agenda_barbearia_test",
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["SECRET_KEY"] = "test-secret-key-for-automated-tests-32b"
os.environ["TURNSTILE_SITE_KEY"] = ""
os.environ["TURNSTILE_SECRET_KEY"] = ""

from app.cli.seed import seed_barbershop  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.antispam import booking_rate_limiter  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def apply_migrations():
    """Executa a migracao Alembic real (incluindo btree_gist) no banco de testes."""
    get_settings.cache_clear()
    backend_dir = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["DATABASE_URL"] = TEST_DATABASE_URL
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(backend_dir),
        env=env,
        check=True,
    )


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine(TEST_DATABASE_URL, future=True)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_maker() as session:
        await session.execute(
            text(
                "TRUNCATE TABLE blocked_phones, appointments, blocked_slots, "
                "working_hours, services, barbers, users, barbershops CASCADE;"
            )
        )
        await session.commit()
        booking_rate_limiter.clear()
        yield session

    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession):
    app = create_app()

    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest_asyncio.fixture
async def seeded_shop(db_session: AsyncSession):
    await seed_barbershop(
        db_session,
        slug="barbearia-teste",
        name="Barbearia Teste",
        whatsapp="11999998888",
        address="Rua Teste, 100",
        manager_name="Carlos Gerente",
        manager_email="gerente@barbearia-teste.com",
        manager_password="gerente123",
        include_second_barber=True,
    )
    return "barbearia-teste"
