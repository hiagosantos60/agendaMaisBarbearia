from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.core.config import get_settings
from app.models import Appointment, Barber, Barbershop
from app.services.telegram import (
    find_chat_id_for_link_token,
    notify_new_appointment,
)


def _sample_entities(barber_chat: str | None, shop_chat: str | None, notify_manager: bool = True):
    shop = Barbershop(
        slug="demo",
        name="Barbearia Demo",
        whatsapp_phone="5511999998888",
        timezone="America/Sao_Paulo",
        telegram_chat_id=shop_chat,
        notify_manager_on_all_bookings=notify_manager,
    )
    barber = Barber(
        name="Lucas",
        telegram_chat_id=barber_chat,
    )
    start = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)  # 15:00 BRT
    appt = Appointment(
        barber_name_snapshot="Lucas",
        service_name_snapshot="Corte + Barba",
        price_cents_snapshot=7000,
        starts_at=start,
        ends_at=start + timedelta(minutes=60),
        customer_name="Rafael Costa",
        customer_phone="5511988887777",
        status="confirmed",
        source="online",
        public_token="tok-tg",
    )
    return shop, barber, appt


@pytest.mark.asyncio
async def test_notify_sends_to_barber_and_manager_with_whatsapp_button(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-token-123")
    get_settings.cache_clear()
    captured_payloads = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_payloads.append(request.read().decode("utf-8"))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

    try:
        shop, barber, appt = _sample_entities(
            barber_chat="111111", shop_chat="222222", notify_manager=True
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
            results = await notify_new_appointment(shop, barber, appt, client=mock_client)

        assert results == [("111111", True), ("222222", True)]
        assert len(captured_payloads) == 2
        assert "https://wa.me/5511988887777" in captured_payloads[0]
        assert "Rafael Costa" in captured_payloads[0]
        assert "15:00" in captured_payloads[0]
    finally:
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_notify_deduplicates_when_barber_and_manager_share_chat_id(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-token-123")
    get_settings.cache_clear()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"ok": True})

    try:
        shop, barber, appt = _sample_entities(
            barber_chat="999999", shop_chat="999999", notify_manager=True
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
            results = await notify_new_appointment(shop, barber, appt, client=mock_client)

        assert calls == 1
        assert results == [("999999", True)]
    finally:
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_notify_is_resilient_to_telegram_outage(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-token-123")
    get_settings.cache_clear()

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout")

    try:
        shop, barber, appt = _sample_entities(barber_chat="111111", shop_chat=None)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
            results = await notify_new_appointment(shop, barber, appt, client=mock_client)

        assert results == [("111111", False)]
    finally:
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_find_chat_id_for_link_token_parses_get_updates(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-token-123")
    get_settings.cache_clear()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "ok": True,
                "result": [
                    {"message": {"text": "/start outro", "chat": {"id": 100}}},
                    {"message": {"text": "/start abc123def", "chat": {"id": 777888}}},
                ],
            },
        )

    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
            chat_id = await find_chat_id_for_link_token("abc123def", client=mock_client)
        assert chat_id == "777888"
    finally:
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
        get_settings.cache_clear()
