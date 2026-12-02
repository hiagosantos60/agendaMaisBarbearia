import hashlib
import hmac
import secrets
import time
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

_password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password, password_hash)
    except Exception:
        return False


def create_access_token(user_id: str, barbershop_id: str, role: str) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": user_id,
        "shop_id": barbershop_id,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=settings.jwt_expire_hours)).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def create_form_token(slug: str, issued_at: float | None = None) -> str:
    """Gera um token HMAC com timestamp para verificar tempo minimo de preenchimento humano."""
    settings = get_settings()
    ts = int(issued_at if issued_at is not None else time.time())
    nonce = secrets.token_hex(6)
    message = f"{slug}:{ts}:{nonce}"
    sig = hmac.new(
        settings.secret_key.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:24]
    return f"{ts}.{nonce}.{sig}"


def verify_form_token(
    token: str | None,
    slug: str,
    min_seconds: float | None = None,
    max_age_seconds: int | None = None,
    now_ts: float | None = None,
) -> tuple[bool, str]:
    if not token:
        return False, "Sessao do formulario invalida. Recarregue a pagina e tente novamente."

    parts = token.split(".")
    if len(parts) != 3:
        return False, "Token do formulario invalido. Recarregue a pagina."

    ts_raw, nonce, provided_sig = parts
    try:
        issued_ts = int(ts_raw)
    except ValueError:
        return False, "Token do formulario corrompido."

    settings = get_settings()
    message = f"{slug}:{issued_ts}:{nonce}"
    expected_sig = hmac.new(
        settings.secret_key.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:24]

    if not hmac.compare_digest(expected_sig, provided_sig):
        return False, "Token do formulario invalido. Recarregue a pagina."

    current_ts = now_ts if now_ts is not None else time.time()
    elapsed = current_ts - issued_ts
    min_wait = settings.min_form_fill_seconds if min_seconds is None else min_seconds
    max_age = settings.max_form_token_age_seconds if max_age_seconds is None else max_age_seconds

    if elapsed < min_wait:
        return False, "Envio rapido demais. Aguarde um instante e tente confirmar novamente."
    if elapsed > max_age:
        return False, "A pagina ficou aberta por muito tempo. Atualize e tente novamente."

    return True, ""
