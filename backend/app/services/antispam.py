import re
import time
from collections import deque

import httpx

from app.core.config import get_settings

# Todos os 67 DDDs oficiais validos no Brasil (ANATEL)
VALID_BR_DDDS: frozenset[str] = frozenset(
    {
        "11", "12", "13", "14", "15", "16", "17", "18", "19",
        "21", "22", "24", "27", "28",
        "31", "32", "33", "34", "35", "37", "38",
        "41", "42", "43", "44", "45", "46", "47", "48", "49",
        "51", "53", "54", "55",
        "61", "62", "63", "64", "65", "66", "67", "68", "69",
        "71", "73", "74", "75", "77", "79",
        "81", "82", "83", "84", "85", "86", "87", "88", "89",
        "91", "92", "93", "94", "95", "96", "97", "98", "99",
    }
)

_TRIVIAL_SEQUENCES: frozenset[str] = frozenset(
    {
        "912345678",
        "987654321",
        "901234567",
        "998765432",
        "911223344",
    }
)


class PhoneValidationError(ValueError):
    pass


def normalize_br_phone(raw: str, *, require_mobile: bool = True) -> str:
    """Valida e normaliza telefone brasileiro para E.164 sem '+' (ex: 5511988887777)."""
    digits = re.sub(r"\D+", "", raw or "")
    if digits.startswith("55") and len(digits) in (12, 13):
        digits = digits[2:]

    if require_mobile:
        if len(digits) != 11:
            raise PhoneValidationError(
                "Informe um celular valido com DDD e 9 digitos (ex: (11) 98888-7777)."
            )
    else:
        if len(digits) not in (10, 11):
            raise PhoneValidationError("Informe um telefone valido com DDD (10 ou 11 digitos).")

    ddd = digits[:2]
    subscriber = digits[2:]

    if ddd not in VALID_BR_DDDS:
        raise PhoneValidationError(f"DDD {ddd} invalido. Verifique o telefone informado.")

    if require_mobile and not subscriber.startswith("9"):
        raise PhoneValidationError(
            "Informe um numero de celular valido (iniciado com 9 apos o DDD)."
        )

    if len(set(subscriber)) == 1 or len(set(subscriber[1:])) == 1 or subscriber in _TRIVIAL_SEQUENCES:
        raise PhoneValidationError("Informe um numero de celular real para concluir o agendamento.")

    return f"55{digits}"


def format_br_phone(normalized: str) -> str:
    digits = re.sub(r"\D+", "", normalized or "")
    if digits.startswith("55") and len(digits) in (12, 13):
        digits = digits[2:]
    if len(digits) == 11:
        return f"({digits[:2]}) {digits[2:7]}-{digits[7:]}"
    if len(digits) == 10:
        return f"({digits[:2]}) {digits[2:6]}-{digits[6:]}"
    return normalized


class InMemoryRateLimiter:
    """Rate limiter deslizante por chave com janela curta e cota diaria (memoria do processo).

    Suficiente com 1 instancia (Cloud Run max-instances=1 ou VPS). Para varias instancias, mover
    para o Postgres/Redis.
    """

    DEFAULT_DAILY_MESSAGE = (
        "Limite diario de agendamentos atingido para este dispositivo. Tente amanha ou fale no WhatsApp."
    )
    DEFAULT_WINDOW_MESSAGE = (
        "Muitas tentativas em pouco tempo. Aguarde alguns minutos antes de tentar novamente."
    )

    def __init__(
        self,
        *,
        daily_message: str | None = None,
        window_message: str | None = None,
        max_keys: int = 50_000,
    ) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = {}
        self._daily_message = daily_message or self.DEFAULT_DAILY_MESSAGE
        self._window_message = window_message or self.DEFAULT_WINDOW_MESSAGE
        self._max_keys = max_keys

    def clear(self) -> None:
        self._hits.clear()

    def _limits(
        self,
        window_seconds: int | None,
        max_per_window: int | None,
        daily_max: int | None,
    ) -> tuple[int, int, int]:
        settings = get_settings()
        return (
            settings.rate_limit_window_seconds if window_seconds is None else window_seconds,
            settings.rate_limit_max_per_window if max_per_window is None else max_per_window,
            settings.rate_limit_daily_max if daily_max is None else daily_max,
        )

    def _prune(self, key: tuple[str, str], now: float, horizon_seconds: float) -> deque[float] | None:
        bucket = self._hits.get(key)
        if bucket is None:
            return None
        cutoff = now - horizon_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if not bucket:
            del self._hits[key]
            return None
        return bucket

    def _evict_stale(self, now: float, horizon_seconds: float) -> None:
        """Evita crescimento sem limite da memoria (ex: IPs aleatorios em ataque)."""
        if len(self._hits) < self._max_keys:
            return
        for key in list(self._hits.keys()):
            self._prune(key, now, horizon_seconds)
        while len(self._hits) >= self._max_keys:
            self._hits.pop(next(iter(self._hits)))

    def is_allowed(
        self,
        scope: str,
        client_key: str,
        *,
        window_seconds: int | None = None,
        max_per_window: int | None = None,
        daily_max: int | None = None,
        now_ts: float | None = None,
    ) -> tuple[bool, str]:
        win_sec, win_max, day_max = self._limits(window_seconds, max_per_window, daily_max)
        now = time.monotonic() if now_ts is None else now_ts
        horizon = 86400.0 if day_max > 0 else float(win_sec)
        bucket = self._prune((scope, client_key or "unknown"), now, horizon)
        if bucket is None:
            return True, ""

        if day_max > 0 and len(bucket) >= day_max:
            return False, self._daily_message

        window_cutoff = now - float(win_sec)
        if sum(1 for ts in bucket if ts >= window_cutoff) >= win_max:
            return False, self._window_message
        return True, ""

    def record(self, scope: str, client_key: str, *, now_ts: float | None = None) -> None:
        now = time.monotonic() if now_ts is None else now_ts
        self._evict_stale(now, 86400.0)
        self._hits.setdefault((scope, client_key or "unknown"), deque()).append(now)

    def check_and_record(
        self,
        scope: str,
        client_key: str,
        *,
        window_seconds: int | None = None,
        max_per_window: int | None = None,
        daily_max: int | None = None,
        now_ts: float | None = None,
    ) -> tuple[bool, str]:
        allowed, message = self.is_allowed(
            scope,
            client_key,
            window_seconds=window_seconds,
            max_per_window=max_per_window,
            daily_max=daily_max,
            now_ts=now_ts,
        )
        if allowed:
            self.record(scope, client_key, now_ts=now_ts)
        return allowed, message


booking_rate_limiter = InMemoryRateLimiter()
login_failure_limiter = InMemoryRateLimiter(
    daily_message="Muitas tentativas de login. Aguarde alguns minutos e tente novamente.",
    window_message="Muitas tentativas de login. Aguarde alguns minutos e tente novamente.",
)


async def verify_turnstile_token(token: str | None, remote_ip: str | None = None) -> bool:
    """Valida Cloudflare Turnstile apenas quando configurado via variaveis de ambiente."""
    settings = get_settings()
    if not settings.turnstile_enabled:
        return True

    if not token:
        return False

    payload = {
        "secret": settings.turnstile_secret_key,
        "response": token,
    }
    if remote_ip:
        payload["remoteip"] = remote_ip

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(
                "https://challenges.cloudflare.com/turnstile/v0/siteverify",
                data=payload,
            )
            data = response.json()
            return bool(data.get("success", False))
    except Exception:
        # Em caso de erro de rede com Cloudflare, rejeita para manter seguranca
        return False
