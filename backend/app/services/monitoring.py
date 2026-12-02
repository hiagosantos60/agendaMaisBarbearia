import html
import logging
import time
from collections import deque
from pathlib import Path

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.timezone import DEFAULT_TIMEZONE, local_now
from app.services.telegram import send_telegram_message

logger = logging.getLogger(__name__)


class AlertDispatcher:
    """Envia alertas de saude/erros para o Telegram do dono do SaaS com cooldown anti-flood."""

    MAX_TRACKED_KEYS = 5_000

    def __init__(self) -> None:
        self._last_sent: dict[str, float] = {}
        self._client_error_hits: dict[str, deque[float]] = {}
        self._frontend_alerts: deque[float] = deque()

    def clear(self) -> None:
        self._last_sent.clear()
        self._client_error_hits.clear()
        self._frontend_alerts.clear()

    def allow_client_report(self, client_ip: str, max_per_minute: int = 10) -> bool:
        now = time.monotonic()
        key = client_ip or "unknown"
        cutoff = now - 60.0
        if key not in self._client_error_hits and len(self._client_error_hits) >= self.MAX_TRACKED_KEYS:
            for ip in list(self._client_error_hits.keys()):
                bucket = self._client_error_hits[ip]
                while bucket and bucket[0] < cutoff:
                    bucket.popleft()
                if not bucket:
                    del self._client_error_hits[ip]
            if len(self._client_error_hits) >= self.MAX_TRACKED_KEYS:
                return False
        bucket = self._client_error_hits.setdefault(key, deque())
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= max_per_minute:
            return False
        bucket.append(now)
        return True

    def allow_frontend_alert(self, now_ts: float | None = None) -> bool:
        """Teto global de alertas vindos do navegador (o fingerprint e controlado pelo cliente)."""
        settings = get_settings()
        now = time.monotonic() if now_ts is None else now_ts
        cutoff = now - 3600.0
        while self._frontend_alerts and self._frontend_alerts[0] < cutoff:
            self._frontend_alerts.popleft()
        if len(self._frontend_alerts) >= settings.frontend_alerts_max_per_hour:
            return False
        self._frontend_alerts.append(now)
        return True

    def _can_send(self, fingerprint: str, now_ts: float | None = None) -> bool:
        settings = get_settings()
        now = time.monotonic() if now_ts is None else now_ts
        last = self._last_sent.get(fingerprint)
        if last is not None and (now - last) < settings.alert_cooldown_seconds:
            return False
        if len(self._last_sent) >= self.MAX_TRACKED_KEYS:
            expired = now - settings.alert_cooldown_seconds
            self._last_sent = {k: v for k, v in self._last_sent.items() if v >= expired}
            if len(self._last_sent) >= self.MAX_TRACKED_KEYS:
                return False
        self._last_sent[fingerprint] = now
        return True

    async def send_alert(
        self,
        *,
        fingerprint: str,
        title: str,
        details: list[tuple[str, str]],
        client: httpx.AsyncClient | None = None,
    ) -> bool:
        settings = get_settings()
        chat_id = settings.admin_alert_telegram_chat_id.strip()
        if not chat_id:
            logger.warning("Alerta [%s] nao enviado: ADMIN_ALERT_TELEGRAM_CHAT_ID nao configurado.", title)
            return False

        if not self._can_send(fingerprint):
            return False

        timestamp = local_now(DEFAULT_TIMEZONE).strftime("%d/%m/%Y %H:%M:%S")
        lines = [f"🚨 <b>{html.escape(title)}</b>", f"🕒 <b>Hora:</b> {timestamp}"]
        for label, value in details:
            clean_val = (value or "-")[:400]
            lines.append(f"• <b>{html.escape(label)}:</b> <code>{html.escape(clean_val)}</code>")

        ok, _ = await send_telegram_message(chat_id, "\n".join(lines), client=client)
        return ok


alert_dispatcher = AlertDispatcher()


async def run_health_checks(db: AsyncSession) -> tuple[bool, dict]:
    """Verifica saude do banco PostgreSQL e do bundle frontend estatico."""
    settings = get_settings()
    checks: dict[str, dict] = {}
    healthy = True

    # 1. Banco de dados + latencia
    started = time.perf_counter()
    try:
        await db.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        checks["database"] = {"status": "ok", "latency_ms": latency_ms}
    except Exception as exc:
        healthy = False
        checks["database"] = {"status": "error", "detail": str(exc)[:180]}
        await alert_dispatcher.send_alert(
            fingerprint="health:database_down",
            title="FALHA NO BANCO DE DADOS",
            details=[
                ("App", settings.app_name),
                ("Erro", f"{type(exc).__name__}: {exc}"),
            ],
        )

    # 2. Bundle frontend estatico (quando STATIC_DIR esta configurado)
    if settings.static_dir:
        index_file = Path(settings.static_dir) / "index.html"
        if index_file.is_file():
            checks["frontend"] = {"status": "ok"}
        else:
            healthy = False
            checks["frontend"] = {"status": "error", "detail": "index.html ausente"}
            await alert_dispatcher.send_alert(
                fingerprint="health:frontend_missing",
                title="FRONTEND ESTÁTICO AUSENTE",
                details=[("STATIC_DIR", settings.static_dir)],
            )
    else:
        checks["frontend"] = {"status": "dev_external"}

    # 3. Configuracao de notificacoes/alertas
    checks["telegram"] = {
        "bot_configured": bool(settings.telegram_bot_token),
        "owner_alerts_configured": bool(settings.admin_alert_telegram_chat_id),
    }

    return healthy, {
        "status": "ok" if healthy else "degraded",
        "app": settings.app_name,
        "checks": checks,
    }
