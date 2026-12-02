import httpx
import pytest

from app.core.config import get_settings
from app.services.monitoring import alert_dispatcher


@pytest.mark.asyncio
async def test_health_endpoint_reports_db_latency_and_status(client: httpx.AsyncClient):
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["checks"]["database"]["status"] == "ok"
    assert isinstance(body["checks"]["database"]["latency_ms"], float)


@pytest.mark.asyncio
async def test_alert_dispatcher_sends_and_deduplicates_within_cooldown(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-token-monitor")
    monkeypatch.setenv("ADMIN_ALERT_TELEGRAM_CHAT_ID", "555999")
    get_settings.cache_clear()
    alert_dispatcher.clear()

    sent_payloads = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent_payloads.append(request.read().decode("utf-8"))
        return httpx.Response(200, json={"ok": True})

    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
            ok1 = await alert_dispatcher.send_alert(
                fingerprint="backend:500:boom",
                title="ERRO 500 NO BACKEND",
                details=[("Rota", "GET /api/boom")],
                client=mock_client,
            )
            ok2 = await alert_dispatcher.send_alert(
                fingerprint="backend:500:boom",
                title="ERRO 500 NO BACKEND",
                details=[("Rota", "GET /api/boom")],
                client=mock_client,
            )
        assert ok1 is True
        assert ok2 is False  # bloqueado pelo cooldown anti-flood
        assert len(sent_payloads) == 1
        assert "555999" in sent_payloads[0]
        assert "ERRO 500 NO BACKEND" in sent_payloads[0]
    finally:
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
        monkeypatch.setenv("ADMIN_ALERT_TELEGRAM_CHAT_ID", "")
        get_settings.cache_clear()
        alert_dispatcher.clear()


@pytest.mark.asyncio
async def test_frontend_client_error_endpoint_accepts_and_rate_limits(
    client: httpx.AsyncClient, monkeypatch
):
    alert_dispatcher.clear()
    called = []

    async def fake_send_alert(**kwargs):
        called.append(kwargs)
        return True

    monkeypatch.setattr(alert_dispatcher, "send_alert", fake_send_alert)

    resp = await client.post(
        "/api/monitoring/client-error",
        json={
            "source": "react_boundary",
            "message": "Cannot read properties of undefined",
            "url": "https://app.example/barbearia-demo",
            "stack": "TypeError: boom\n  at BookingPage.tsx:42",
        },
        headers={"x-forwarded-for": "10.9.9.1"},
    )
    assert resp.status_code == 202
    assert len(called) == 1
    assert called[0]["title"] == "ERRO NO FRONTEND (CLIENTE)"

    # Rate limit apos 10 relatos no mesmo minuto pelo mesmo IP
    for _ in range(9):
        r = await client.post(
            "/api/monitoring/client-error",
            json={"source": "window_error", "message": "Erro repetido"},
            headers={"x-forwarded-for": "10.9.9.1"},
        )
        assert r.status_code == 202

    r_limited = await client.post(
        "/api/monitoring/client-error",
        json={"source": "window_error", "message": "Excesso"},
        headers={"x-forwarded-for": "10.9.9.1"},
    )
    assert r_limited.status_code == 429
