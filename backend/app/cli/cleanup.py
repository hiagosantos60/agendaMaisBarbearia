import argparse
import asyncio
from datetime import timedelta

from sqlalchemy import delete

from app.core.database import async_session_factory
from app.core.timezone import utc_now
from app.models import Appointment, BlockedSlot


async def cleanup_old_records(retention_days: int) -> tuple[int, int]:
    cutoff = utc_now() - timedelta(days=max(7, retention_days))
    async with async_session_factory() as session:
        appt_res = await session.execute(
            delete(Appointment).where(Appointment.ends_at < cutoff)
        )
        block_res = await session.execute(
            delete(BlockedSlot).where(BlockedSlot.ends_at < cutoff)
        )
        await session.commit()
        return appt_res.rowcount or 0, block_res.rowcount or 0


async def _run() -> None:
    parser = argparse.ArgumentParser(
        description="Remove agendamentos e bloqueios antigos para manter o banco enxuto (ex: Supabase Free Tier)."
    )
    parser.add_argument(
        "--days",
        type=int,
        default=730,
        help="Mantem os ultimos N dias de historico (padrao: 730 dias = 2 anos).",
    )
    args = parser.parse_args()
    appts, blocks = await cleanup_old_records(args.days)
    print(
        f"Limpeza concluida (> {args.days} dias): "
        f"{appts} agendamento(s) e {blocks} bloqueio(s) removidos."
    )


if __name__ == "__main__":
    asyncio.run(_run())
