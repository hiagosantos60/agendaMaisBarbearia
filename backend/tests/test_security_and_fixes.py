import time as pytime

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import DEFAULT_DEV_SECRET_KEY, Settings, get_settings
from app.core.security import create_form_token
from app.models import Barber, Barbershop
from app.services.antispam import booking_rate_limiter, login_failure_limiter
from app.services.monitoring import alert_dispatcher

MANAGER_EMAIL = "gerente@barbearia-teste.com"
MANAGER_PASSWORD = "gerente123"


def _aged_form_token(slug: str) -> str:
    return create_form_token(slug, issued_at=pytime.time() - 10)


async def _first_slots(client: httpx.AsyncClient, slug: str):
    shop = (await client.get(f"/api/public/{slug}")).json()
    barber = shop["barbers"][0]
    service = shop["services"][0]
    days = (
        await client.get(
            f"/api/public/{slug}/available-days",
            params={"barber_id": barber["id"], "service_id": service["id"]},
        )
    ).json()
    day = next(d for d in days if d["available_count"] >= 3)
    slots = (
        await client.get(
            f"/api/public/{slug}/availability",
            params={"barber_id": barber["id"], "service_id": service["id"], "date": day["date"]},
        )
    ).json()
    return barber, service, day["date"], slots


async def _login(client: httpx.AsyncClient, slug: str, email: str, password: str, ip: str = "10.5.0.1"):
    return await client.post(
        "/api/auth/login",
        json={"slug": slug, "email": email, "password": password},
        headers={"x-forwarded-for": ip},
    )


@pytest.fixture(autouse=True)
def _reset_limiters():
    booking_rate_limiter.clear()
    login_failure_limiter.clear()
    alert_dispatcher.clear()
    yield
    booking_rate_limiter.clear()
    login_failure_limiter.clear()
    alert_dispatcher.clear()


@pytest.mark.asyncio
async def test_invalid_phone_attempts_do_not_consume_ip_quota(
    client: httpx.AsyncClient, seeded_shop: str
):
    barber, service, _, slots = await _first_slots(client, seeded_shop)
    window_max = get_settings().rate_limit_max_per_window
    for _ in range(window_max + 2):
        r_bad = await client.post(
            f"/api/public/{seeded_shop}/appointments",
            json={
                "barber_id": barber["id"],
                "service_id": service["id"],
                "starts_at": slots[0]["starts_at"],
                "customer_name": "Cliente Distraido",
                "customer_phone": "(00) 98888-7777",
                "form_token": _aged_form_token(seeded_shop),
                "website": "",
            },
            headers={"x-forwarded-for": "10.7.0.1"},
        )
        assert r_bad.status_code == 422

    r_ok = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber["id"],
            "service_id": service["id"],
            "starts_at": slots[0]["starts_at"],
            "customer_name": "Cliente Distraido",
            "customer_phone": "(11) 98765-1122",
            "form_token": _aged_form_token(seeded_shop),
            "website": "",
        },
        headers={"x-forwarded-for": "10.7.0.1"},
    )
    assert r_ok.status_code == 201


@pytest.mark.asyncio
async def test_spoofed_forwarded_for_does_not_bypass_rate_limit(
    client: httpx.AsyncClient, seeded_shop: str
):
    barber, service, _, slots = await _first_slots(client, seeded_shop)
    # Proxy confiavel acrescenta o IP real (10.8.0.1) ao final; o cliente forja o primeiro valor
    for _ in range(get_settings().rate_limit_max_per_window):
        booking_rate_limiter.record(seeded_shop, "10.8.0.1")

    r_spoof = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber["id"],
            "service_id": service["id"],
            "starts_at": slots[1]["starts_at"],
            "customer_name": "Bot Esperto",
            "customer_phone": "(11) 98765-3344",
            "form_token": _aged_form_token(seeded_shop),
            "website": "",
        },
        headers={"x-forwarded-for": "1.2.3.4, 10.8.0.1"},
    )
    assert r_spoof.status_code == 429


@pytest.mark.asyncio
async def test_login_lockout_after_repeated_failures(client: httpx.AsyncClient, seeded_shop: str):
    max_failures = get_settings().login_max_failures_per_account
    for _ in range(max_failures):
        r = await _login(client, seeded_shop, MANAGER_EMAIL, "senha-errada")
        assert r.status_code == 401

    r_locked = await _login(client, seeded_shop, MANAGER_EMAIL, MANAGER_PASSWORD)
    assert r_locked.status_code == 429

    # Outra conta do mesmo IP continua podendo entrar (limite por conta < limite por IP)
    r_other = await _login(client, seeded_shop, f"barbeiro@{seeded_shop}.com", "barbeiro123")
    assert r_other.status_code == 200


@pytest.mark.asyncio
async def test_change_password_flow(client: httpx.AsyncClient, seeded_shop: str):
    assert (await _login(client, seeded_shop, MANAGER_EMAIL, MANAGER_PASSWORD)).status_code == 200

    r_wrong = await client.post(
        "/api/auth/change-password",
        json={"current_password": "nao-e-essa", "new_password": "nova-senha-123"},
    )
    assert r_wrong.status_code == 400

    r_short = await client.post(
        "/api/auth/change-password",
        json={"current_password": MANAGER_PASSWORD, "new_password": "curta"},
    )
    assert r_short.status_code == 422

    r_ok = await client.post(
        "/api/auth/change-password",
        json={"current_password": MANAGER_PASSWORD, "new_password": "nova-senha-123"},
    )
    assert r_ok.status_code == 200

    await client.post("/api/auth/logout")
    client.cookies.clear()
    assert (await _login(client, seeded_shop, MANAGER_EMAIL, MANAGER_PASSWORD)).status_code == 401
    assert (await _login(client, seeded_shop, MANAGER_EMAIL, "nova-senha-123")).status_code == 200


@pytest.mark.asyncio
async def test_login_sets_firebase_compatible_session_cookie(client: httpx.AsyncClient, seeded_shop: str):
    r = await _login(client, seeded_shop, MANAGER_EMAIL, MANAGER_PASSWORD)
    assert r.status_code == 200
    assert "__session=" in r.headers.get("set-cookie", "")


@pytest.mark.asyncio
async def test_timezone_setting_shifts_public_slots(
    client: httpx.AsyncClient, seeded_shop: str, db_session: AsyncSession
):
    assert (await _login(client, seeded_shop, MANAGER_EMAIL, MANAGER_PASSWORD)).status_code == 200

    r_invalid = await client.patch("/api/admin/settings", json={"timezone": "Marte/Olympus"})
    assert r_invalid.status_code == 422

    r_tz = await client.patch("/api/admin/settings", json={"timezone": "America/Manaus"})
    assert r_tz.status_code == 200
    assert r_tz.json()["timezone"] == "America/Manaus"

    _, _, _, slots = await _first_slots(client, seeded_shop)
    assert slots[0]["starts_at"].endswith("-04:00")

    shop = (
        await db_session.execute(select(Barbershop).where(Barbershop.slug == seeded_shop))
    ).scalar_one()
    assert shop.timezone == "America/Manaus"


@pytest.mark.asyncio
async def test_blocking_over_confirmed_appointment_reports_conflict(
    client: httpx.AsyncClient, seeded_shop: str
):
    barber, service, target_date, slots = await _first_slots(client, seeded_shop)
    r_book = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber["id"],
            "service_id": service["id"],
            "starts_at": slots[0]["starts_at"],
            "customer_name": "Cliente Marcado",
            "customer_phone": "(11) 98765-5566",
            "form_token": _aged_form_token(seeded_shop),
            "website": "",
        },
        headers={"x-forwarded-for": "10.9.0.1"},
    )
    assert r_book.status_code == 201

    assert (await _login(client, seeded_shop, MANAGER_EMAIL, MANAGER_PASSWORD)).status_code == 200
    r_block = await client.post(
        "/api/admin/blocked-slots",
        json={"scope": "barber", "barber_id": barber["id"], "mode": "full_day", "start_date": target_date},
    )
    assert r_block.status_code == 201
    assert r_block.json()["conflicting_appointments"] == 1

    r_holiday_other_day = await client.post(
        "/api/admin/blocked-slots",
        json={"scope": "barbershop", "mode": "full_day", "start_date": "2030-01-01"},
    )
    assert r_holiday_other_day.status_code == 201
    assert r_holiday_other_day.json()["conflicting_appointments"] == 0


@pytest.mark.asyncio
async def test_frontend_alerts_have_global_hourly_cap(client: httpx.AsyncClient, monkeypatch):
    sent = []

    async def fake_send_alert(**kwargs):
        sent.append(kwargs["fingerprint"])
        return True

    monkeypatch.setattr(alert_dispatcher, "send_alert", fake_send_alert)
    cap = get_settings().frontend_alerts_max_per_hour
    for idx in range(cap + 5):
        r = await client.post(
            "/api/monitoring/client-error",
            json={"source": "window_error", "message": f"erro aleatorio {idx}"},
            headers={"x-forwarded-for": f"10.66.{idx // 200}.{idx % 200}"},
        )
        assert r.status_code == 202
    assert len(sent) == cap


@pytest.mark.asyncio
async def test_telegram_webhook_links_barber_with_start_token(
    client: httpx.AsyncClient, seeded_shop: str, db_session: AsyncSession, monkeypatch
):
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "segredo-webhook-teste")
    get_settings.cache_clear()
    sent_messages = []

    async def fake_send(chat_id, text, **kwargs):
        sent_messages.append((chat_id, text))
        return True, "ok"

    monkeypatch.setattr("app.api.telegram_webhook.send_telegram_message", fake_send)
    try:
        assert (
            await _login(client, seeded_shop, f"barbeiro@{seeded_shop}.com", "barbeiro123")
        ).status_code == 200
        r_link = await client.post("/api/admin/telegram/link-token", json={"target": "barber"})
        assert r_link.status_code == 200
        token = r_link.json()["link_token"]

        update = {"update_id": 1, "message": {"text": f"/start {token}", "chat": {"id": 424242}}}
        r_forbidden = await client.post(
            "/api/telegram/webhook",
            json=update,
            headers={"X-Telegram-Bot-Api-Secret-Token": "errado"},
        )
        assert r_forbidden.status_code == 403

        r_hook = await client.post(
            "/api/telegram/webhook",
            json=update,
            headers={"X-Telegram-Bot-Api-Secret-Token": "segredo-webhook-teste"},
        )
        assert r_hook.status_code == 200
        assert sent_messages and sent_messages[-1][0] == "424242"

        barber = (
            await db_session.execute(select(Barber).where(Barber.name == "Lucas Mendes"))
        ).scalar_one()
        await db_session.refresh(barber)
        assert barber.telegram_chat_id == "424242"
        assert barber.telegram_link_token is None

        # "Confirmar vinculo" no painel agora responde sucesso imediatamente
        r_verify = await client.post("/api/admin/telegram/verify", json={"target": "barber"})
        assert r_verify.status_code == 200
    finally:
        monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "")
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_telegram_webhook_disabled_without_secret(client: httpx.AsyncClient):
    r = await client.post("/api/telegram/webhook", json={"update_id": 1})
    assert r.status_code == 404


def test_production_requires_real_secret_key():
    with pytest.raises(ValidationError):
        Settings(app_env="production", secret_key=DEFAULT_DEV_SECRET_KEY)
    with pytest.raises(ValidationError):
        Settings(app_env="production", secret_key="curta")

    prod = Settings(app_env="production", secret_key="x" * 40, cookie_secure=False)
    assert prod.cookie_secure is True
