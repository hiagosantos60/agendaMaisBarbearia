import time as pytime
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_form_token
from app.models import Appointment, Barber, Barbershop, Service
from app.services.antispam import booking_rate_limiter


def _aged_form_token(slug: str) -> str:
    return create_form_token(slug, issued_at=pytime.time() - 10)


async def _find_first_open_slot(
    client: httpx.AsyncClient, slug: str, barber_id: str, service_id: str
):
    days_resp = await client.get(
        f"/api/public/{slug}/available-days",
        params={"barber_id": barber_id, "service_id": service_id},
    )
    assert days_resp.status_code == 200
    open_day = next(d for d in days_resp.json() if d["available_count"] >= 3)

    slots_resp = await client.get(
        f"/api/public/{slug}/availability",
        params={"barber_id": barber_id, "service_id": service_id, "date": open_day["date"]},
    )
    assert slots_resp.status_code == 200
    return open_day["date"], slots_resp.json()


@pytest.mark.asyncio
async def test_public_booking_multi_barber_and_overlap_protection(
    client: httpx.AsyncClient, seeded_shop: str
):
    shop_resp = await client.get(f"/api/public/{seeded_shop}")
    assert shop_resp.status_code == 200
    shop = shop_resp.json()
    assert len(shop["barbers"]) == 2
    assert len(shop["services"]) == 3

    barber_1 = shop["barbers"][0]
    barber_2 = shop["barbers"][1]
    corte_30 = next(s for s in shop["services"] if s["duration_minutes"] == 30)
    combo_60 = next(s for s in shop["services"] if s["duration_minutes"] == 60)

    target_date, slots_combo = await _find_first_open_slot(
        client, seeded_shop, barber_1["id"], combo_60["id"]
    )
    chosen = slots_combo[0]

    # 1. Cliente A agenda Combo 60min com Barbeiro 1
    resp1 = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber_1["id"],
            "service_id": combo_60["id"],
            "starts_at": chosen["starts_at"],
            "customer_name": "Cliente Um",
            "customer_phone": "(11) 98888-1111",
            "form_token": _aged_form_token(seeded_shop),
            "website": "",
        },
        headers={"x-forwarded-for": "10.0.0.1"},
    )
    assert resp1.status_code == 201, resp1.text
    booking1 = resp1.json()
    assert booking1["barber_name"] == barber_1["name"]
    assert "https://wa.me/" in booking1["whatsapp_contact_url"]

    # 2. Confirmacao somente leitura + download .ics funcionam
    conf_resp = await client.get(
        f"/api/public/{seeded_shop}/appointments/{booking1['public_token']}"
    )
    assert conf_resp.status_code == 200
    ics_resp = await client.get(booking1["ics_download_url"])
    assert ics_resp.status_code == 200
    assert "BEGIN:VCALENDAR" in ics_resp.text

    # 3. Nao existe cancelamento publico
    no_cancel = await client.post(
        f"/api/public/{seeded_shop}/appointments/{booking1['public_token']}/cancel"
    )
    assert no_cancel.status_code in (404, 405)

    # 4. Cliente B consegue agendar o MESMO horario com o BARBEIRO 2
    resp2 = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber_2["id"],
            "service_id": corte_30["id"],
            "starts_at": chosen["starts_at"],
            "customer_name": "Cliente Dois",
            "customer_phone": "(11) 98888-2222",
            "form_token": _aged_form_token(seeded_shop),
            "website": "",
        },
        headers={"x-forwarded-for": "10.0.0.2"},
    )
    assert resp2.status_code == 201, resp2.text

    # 5. Cliente C tenta agendar 30min no MEIO do Combo de 60min do Barbeiro 1 -> 409 Conflict!
    mid_slot = (
        datetime.fromisoformat(chosen["starts_at"]) + timedelta(minutes=30)
    ).isoformat()
    resp_conflict = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber_1["id"],
            "service_id": corte_30["id"],
            "starts_at": mid_slot,
            "customer_name": "Cliente Tres",
            "customer_phone": "(11) 98888-3333",
            "form_token": _aged_form_token(seeded_shop),
            "website": "",
        },
        headers={"x-forwarded-for": "10.0.0.3"},
    )
    assert resp_conflict.status_code == 409

    # Verifica tambem que o horario sumiu da disponibilidade do Barbeiro 1
    after_slots = await client.get(
        f"/api/public/{seeded_shop}/availability",
        params={"barber_id": barber_1["id"], "service_id": corte_30["id"], "date": target_date},
    )
    after_starts = [s["starts_at"] for s in after_slots.json()]
    assert chosen["starts_at"] not in after_starts
    assert mid_slot not in after_starts


@pytest.mark.asyncio
async def test_postgres_exclusion_constraint_blocks_raw_overlap(
    db_session: AsyncSession, seeded_shop: str
):
    """Prova que a ExclusionConstraint do PostgreSQL bloqueia sobreposicoes no nivel do banco."""
    shop = (await db_session.execute(select(Barbershop).where(Barbershop.slug == seeded_shop))).scalar_one()
    barber = (await db_session.execute(select(Barber).where(Barber.barbershop_id == shop.id))).scalars().first()
    service = (await db_session.execute(select(Service).where(Service.barbershop_id == shop.id))).scalars().first()

    start_a = datetime(2026, 12, 10, 14, 0, tzinfo=UTC)
    a1 = Appointment(
        barbershop_id=shop.id,
        barber_id=barber.id,
        service_id=service.id,
        barber_name_snapshot=barber.name,
        service_name_snapshot=service.name,
        price_cents_snapshot=service.price_cents,
        starts_at=start_a,
        ends_at=start_a + timedelta(minutes=60),
        customer_name="Teste DB 1",
        customer_phone="5511988881010",
        status="confirmed",
        source="online",
        public_token="tok-db-1",
    )
    db_session.add(a1)
    await db_session.commit()

    # Tenta inserir sobreposicao parcial 14:30-15:00 para o mesmo barbeiro
    a2 = Appointment(
        barbershop_id=shop.id,
        barber_id=barber.id,
        service_id=service.id,
        barber_name_snapshot=barber.name,
        service_name_snapshot=service.name,
        price_cents_snapshot=service.price_cents,
        starts_at=start_a + timedelta(minutes=30),
        ends_at=start_a + timedelta(minutes=60),
        customer_name="Teste DB 2",
        customer_phone="5511988882020",
        status="confirmed",
        source="online",
        public_token="tok-db-2",
    )
    db_session.add(a2)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_antibot_layers_block_abuse(
    client: httpx.AsyncClient, seeded_shop: str, monkeypatch
):
    shop = (await client.get(f"/api/public/{seeded_shop}")).json()
    barber = shop["barbers"][0]
    service = shop["services"][0]
    _, slots = await _find_first_open_slot(client, seeded_shop, barber["id"], service["id"])

    # 1. Honeypot preenchido -> 400
    r_honey = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber["id"],
            "service_id": service["id"],
            "starts_at": slots[0]["starts_at"],
            "customer_name": "Bot Spam",
            "customer_phone": "(11) 98765-4320",
            "form_token": _aged_form_token(seeded_shop),
            "website": "http://spam.example",
        },
        headers={"x-forwarded-for": "10.0.1.1"},
    )
    assert r_honey.status_code == 400

    # 2. Envio rapido demais (< 2s) -> 400
    fresh_token = create_form_token(seeded_shop, issued_at=pytime.time())
    r_fast = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber["id"],
            "service_id": service["id"],
            "starts_at": slots[0]["starts_at"],
            "customer_name": "Bot Rapido",
            "customer_phone": "(11) 98765-4320",
            "form_token": fresh_token,
            "website": "",
        },
        headers={"x-forwarded-for": "10.0.1.2"},
    )
    assert r_fast.status_code == 400

    # 3. Telefones falsos / DDD inexistente -> 422
    for bad_phone in ["(00) 98888-7777", "(11) 99999-9999", "(11) 91234-5678", "(11) 3333-4444"]:
        booking_rate_limiter.clear()
        r_bad = await client.post(
            f"/api/public/{seeded_shop}/appointments",
            json={
                "barber_id": barber["id"],
                "service_id": service["id"],
                "starts_at": slots[0]["starts_at"],
                "customer_name": "Fake Phone",
                "customer_phone": bad_phone,
                "form_token": _aged_form_token(seeded_shop),
                "website": "",
            },
            headers={"x-forwarded-for": "10.0.1.3"},
        )
        assert r_bad.status_code == 422, f"Esperava 422 para {bad_phone}, obteve {r_bad.status_code}"

    # 4. Limite maximo de agendamentos ativos por telefone (padrao = 2) -> 3o retorna 429
    booking_rate_limiter.clear()
    same_phone = "(11) 98111-2233"
    for idx in range(2):
        r_ok = await client.post(
            f"/api/public/{seeded_shop}/appointments",
            json={
                "barber_id": barber["id"],
                "service_id": service["id"],
                "starts_at": slots[idx]["starts_at"],
                "customer_name": f"Cliente {idx}",
                "customer_phone": same_phone,
                "form_token": _aged_form_token(seeded_shop),
                "website": "",
            },
            headers={"x-forwarded-for": f"10.0.2.{idx}"},
        )
        assert r_ok.status_code == 201

    r_third = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber["id"],
            "service_id": service["id"],
            "starts_at": slots[2]["starts_at"],
            "customer_name": "Cliente Excesso",
            "customer_phone": same_phone,
            "form_token": _aged_form_token(seeded_shop),
            "website": "",
        },
        headers={"x-forwarded-for": "10.0.2.99"},
    )
    assert r_third.status_code == 429

    # 5. Rate limit por IP (janela cheia de agendamentos concluidos -> proxima tentativa retorna 429)
    booking_rate_limiter.clear()
    for _ in range(get_settings().rate_limit_max_per_window):
        booking_rate_limiter.record(seeded_shop, "10.0.9.9")
    r_rl = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber["id"],
            "service_id": service["id"],
            "starts_at": slots[2]["starts_at"],
            "customer_name": "Rate Limited",
            "customer_phone": "(11) 98222-3344",
            "form_token": _aged_form_token(seeded_shop),
            "website": "",
        },
        headers={"x-forwarded-for": "10.0.9.9"},
    )
    assert r_rl.status_code == 429

    # 6. Turnstile ativado sem token -> 400
    booking_rate_limiter.clear()
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "site-key")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "secret-key")
    get_settings.cache_clear()
    try:
        r_ts = await client.post(
            f"/api/public/{seeded_shop}/appointments",
            json={
                "barber_id": barber["id"],
                "service_id": service["id"],
                "starts_at": slots[2]["starts_at"],
                "customer_name": "Sem Turnstile",
                "customer_phone": "(11) 98333-4455",
                "form_token": _aged_form_token(seeded_shop),
                "website": "",
                "turnstile_token": None,
            },
            headers={"x-forwarded-for": "10.0.8.8"},
        )
        assert r_ts.status_code == 400
    finally:
        monkeypatch.setenv("TURNSTILE_SITE_KEY", "")
        monkeypatch.setenv("TURNSTILE_SECRET_KEY", "")
        get_settings.cache_clear()
