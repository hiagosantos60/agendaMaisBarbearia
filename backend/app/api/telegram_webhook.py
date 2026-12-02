import hmac
import logging

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.models import Barber, Barbershop
from app.services.telegram import parse_start_token, send_telegram_message

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/telegram", tags=["telegram"])

HELP_TEXT = (
    "💈 Este bot envia os avisos de novos agendamentos da sua barbearia.\n"
    "Para conectar, abra o painel → aba <b>Telegram</b> → <b>Gerar link de conexão</b> "
    "e toque em <b>Iniciar</b> por aquele link."
)


@router.post("/webhook", include_in_schema=False)
async def telegram_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
    secret_header: str | None = Header(default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
):
    settings = get_settings()
    expected = settings.telegram_webhook_secret
    if not expected:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook desativado.")
    if not secret_header or not hmac.compare_digest(secret_header, expected):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Assinatura invalida.")

    try:
        update = await request.json()
    except Exception:
        return {"ok": True}

    message = update.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    if chat_id is None:
        return {"ok": True}
    chat_id = str(chat_id)

    token = parse_start_token(message.get("text"))
    if not token:
        await send_telegram_message(chat_id, HELP_TEXT)
        return {"ok": True}

    entity: Barber | Barbershop | None = (
        await db.execute(select(Barber).where(Barber.telegram_link_token == token))
    ).scalar_one_or_none()
    label = f"Barbeiro {entity.name}" if entity is not None else ""
    if entity is None:
        entity = (
            await db.execute(select(Barbershop).where(Barbershop.telegram_link_token == token))
        ).scalar_one_or_none()
        label = f"Barbearia {entity.name}" if entity is not None else ""

    if entity is None:
        await send_telegram_message(
            chat_id,
            "⚠️ Link de conexão inválido ou já utilizado. Gere um novo link no painel.",
        )
        return {"ok": True}

    entity.telegram_chat_id = chat_id
    entity.telegram_link_token = None
    await db.commit()
    logger.info("Telegram vinculado via webhook (%s).", label)

    await send_telegram_message(
        chat_id,
        f"✅ <b>Telegram conectado com sucesso!</b>\nVoce recebera aqui os avisos de agendamento ({label}).",
    )
    return {"ok": True}
