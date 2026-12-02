import argparse
import asyncio
from datetime import time
from zoneinfo import available_timezones

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.core.security import hash_password
from app.models import Barber, Barbershop, Service, User, WorkingHours
from app.services.antispam import normalize_br_phone

# Caminhos usados pelo proprio app (frontend/API) que nao podem virar slug de barbearia
RESERVED_SLUGS = frozenset({"api", "assets", "admin", "privacidade", "static", "health"})

DEFAULT_ROUTINE = [
    # 0=Segunda .. 6=Domingo (Ter-Sab aberto 09:00-19:00 com almoco 12:00-13:00)
    (0, False, time(9, 0), time(19, 0), time(12, 0), time(13, 0)),
    (1, True, time(9, 0), time(19, 0), time(12, 0), time(13, 0)),
    (2, True, time(9, 0), time(19, 0), time(12, 0), time(13, 0)),
    (3, True, time(9, 0), time(19, 0), time(12, 0), time(13, 0)),
    (4, True, time(9, 0), time(19, 0), time(12, 0), time(13, 0)),
    (5, True, time(9, 0), time(18, 0), time(12, 0), time(13, 0)),
    (6, False, time(9, 0), time(14, 0), None, None),
]


def build_default_working_hours(barber_id) -> list[WorkingHours]:
    return [
        WorkingHours(
            barber_id=barber_id,
            weekday=weekday,
            is_open=is_open,
            open_time=open_t,
            close_time=close_t,
            break_start=break_s,
            break_end=break_e,
        )
        for weekday, is_open, open_t, close_t, break_s, break_e in DEFAULT_ROUTINE
    ]


async def seed_barbershop(
    db: AsyncSession,
    *,
    slug: str,
    name: str,
    whatsapp: str,
    address: str,
    manager_name: str,
    manager_email: str,
    manager_password: str,
    include_second_barber: bool = True,
    timezone: str = "America/Sao_Paulo",
) -> bool:
    existing = await db.execute(select(Barbershop).where(Barbershop.slug == slug))
    if existing.scalar_one_or_none() is not None:
        return False

    shop = Barbershop(
        slug=slug.strip().lower(),
        name=name.strip(),
        whatsapp_phone=normalize_br_phone(whatsapp, require_mobile=False),
        address=address.strip() or None,
        timezone=timezone,
    )
    db.add(shop)
    await db.flush()

    manager_user = User(
        barbershop_id=shop.id,
        name=manager_name,
        email=manager_email.strip().lower(),
        password_hash=hash_password(manager_password),
        role="manager",
    )
    db.add(manager_user)
    await db.flush()

    barber_1 = Barber(
        barbershop_id=shop.id,
        user_id=manager_user.id,
        name=manager_name,
        phone=shop.whatsapp_phone,
        sort_order=0,
    )
    db.add(barber_1)
    await db.flush()
    db.add_all(build_default_working_hours(barber_1.id))

    if include_second_barber:
        barber_2_user = User(
            barbershop_id=shop.id,
            name="Lucas Mendes",
            email=f"barbeiro@{slug}.com",
            password_hash=hash_password("barbeiro123"),
            role="barber",
        )
        db.add(barber_2_user)
        await db.flush()

        barber_2 = Barber(
            barbershop_id=shop.id,
            user_id=barber_2_user.id,
            name="Lucas Mendes",
            phone="5511977776666",
            sort_order=1,
        )
        db.add(barber_2)
        await db.flush()
        db.add_all(build_default_working_hours(barber_2.id))

    default_services = [
        Service(
            barbershop_id=shop.id,
            name="Corte Social / Degrade",
            duration_minutes=30,
            price_cents=4500,
            sort_order=0,
        ),
        Service(
            barbershop_id=shop.id,
            name="Barba Completa",
            duration_minutes=30,
            price_cents=3500,
            sort_order=1,
        ),
        Service(
            barbershop_id=shop.id,
            name="Combo Corte + Barba",
            duration_minutes=60,
            price_cents=7000,
            sort_order=2,
        ),
    ]
    db.add_all(default_services)
    await db.commit()
    return True


async def _run() -> None:
    parser = argparse.ArgumentParser(description="Cria uma barbearia (demo ou cliente SaaS).")
    parser.add_argument("--demo", action="store_true", help="Cria a barbearia demo padrao")
    parser.add_argument("--slug", default="barbearia-demo")
    parser.add_argument("--name", default="Barbearia Demo")
    parser.add_argument("--whatsapp", default="11999998888")
    parser.add_argument("--address", default="Rua das Tesouras, 120 - Centro")
    parser.add_argument("--manager-name", default="Carlos (Gerente)")
    parser.add_argument("--manager-email", default="gerente@barbearia-demo.com")
    parser.add_argument("--manager-password", default="gerente123")
    parser.add_argument(
        "--timezone",
        default="America/Sao_Paulo",
        help="Fuso IANA da barbearia (ex: America/Manaus, America/Cuiaba, America/Rio_Branco)",
    )
    parser.add_argument(
        "--single-barber",
        action="store_true",
        help="Cria apenas o gerente sem segundo barbeiro demo",
    )
    args = parser.parse_args()

    if args.timezone not in available_timezones():
        parser.error(f"Fuso horario invalido: {args.timezone}")
    if args.slug.strip().lower() in RESERVED_SLUGS:
        parser.error(f"O slug '{args.slug}' e reservado pelo sistema. Escolha outro.")

    async with async_session_factory() as session:
        created = await seed_barbershop(
            session,
            slug=args.slug,
            name=args.name,
            whatsapp=args.whatsapp,
            address=args.address,
            manager_name=args.manager_name,
            manager_email=args.manager_email,
            manager_password=args.manager_password,
            include_second_barber=not args.single_barber,
            timezone=args.timezone,
        )

    if created:
        print(f"Barbearia '{args.slug}' criada com sucesso!")
        print(f"  Link publico: /{args.slug}")
        print(f"  Painel admin: /{args.slug}/admin")
        print(f"  Login Gerente: {args.manager_email} / {args.manager_password}")
        if not args.single_barber:
            print(f"  Login Barbeiro: barbeiro@{args.slug}.com / barbeiro123")
    else:
        print(f"Barbearia '{args.slug}' ja existe (nenhuma alteracao feita).")


if __name__ == "__main__":
    asyncio.run(_run())
