import asyncio
import html
import logging
from urllib.parse import quote

import httpx

from app.core.config import get_settings
from app.core.timezone import to_local
from app.models import Appointment, Barber, Barbershop
from app.services.antispam import format_br_phone

logger = logging.getLogger(__name__)

WEEKDAYS_PT = [
    "Segunda",
    "Terca",
    "Quarta",
    "Quinta",
    "Sexta",
    "Sabado",
    "Domingo",
]


def format_price_brl(price_cents: int) -> str:
    reais = price_cents / 100.0
    return f"R$ {reais:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def build_whatsapp_url(phone: str, text: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    return f"https://wa.me/{digits}?text={quote(text)}"


def build_client_cancel_whatsapp_url(appointment: Appointment, barbershop: Barbershop) -> str:
    local_start = to_local(appointment.starts_at, barbershop.timezone)
    day_str = local_start.strftime("%d/%m/%Y")
    hour_str = local_start.strftime("%H:%M")
    text = (
        f"Ola! Agendei {appointment.service_name_snapshot} com {appointment.barber_name_snapshot} "
        f"no dia {day_str} as {hour_str} (nome: {appointment.customer_name}). "
        f"Gostaria de falar sobre meu horario."
    )
    return build_whatsapp_url(barbershop.whatsapp_phone, text)


def format_new_appointment_telegram_payload(
    appointment: Appointment, barbershop: Barbershop
) -> tuple[str, str]:
    local_start = to_local(appointment.starts_at, barbershop.timezone)
    weekday_name = WEEKDAYS_PT[local_start.weekday()]
    date_label = f"{weekday_name}, {local_start.strftime('%d/%m')} as {local_start.strftime('%H:%M')}"
    phone_display = format_br_phone(appointment.customer_phone)
    price_display = format_price_brl(appointment.price_cents_snapshot)

    wa_greeting = (
        f"Ola {appointment.customer_name}! Aqui e da {barbershop.name}. "
        f"Recebemos seu agendamento de {appointment.service_name_snapshot} com "
        f"{appointment.barber_name_snapshot} em {local_start.strftime('%d/%m as %H:%M')}."
    )
    wa_url = build_whatsapp_url(appointment.customer_phone, wa_greeting)

    text = (
        f"💈 <b>Novo Agendamento!</b>\n\n"
        f"🏪 <b>Barbearia:</b> {html.escape(barbershop.name)}\n"
        f"✂️ <b>Barbeiro:</b> {html.escape(appointment.barber_name_snapshot)}\n"
        f"🧔 <b>Cliente:</b> {html.escape(appointment.customer_name)}\n"
        f"📱 <b>Telefone:</b> {html.escape(phone_display)}\n"
        f"📋 <b>Servico:</b> {html.escape(appointment.service_name_snapshot)} ({price_display})\n"
        f"📅 <b>Horario:</b> {html.escape(date_label)}"
    )
    return text, wa_url


async def send_telegram_message(
    chat_id: str,
    text: str,
    *,
    button_label: str | None = None,
    button_url: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> tuple[bool, str]:
    settings = get_settings()
    if not settings.telegram_bot_token:
        logger.info("TELEGRAM_BOT_TOKEN nao configurado; notificacao ignorada.")
        return False, "TELEGRAM_BOT_TOKEN nao configurado no servidor."

    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    payload: dict = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if button_label and button_url:
        payload["reply_markup"] = {
            "inline_keyboard": [[{"text": button_label, "url": button_url}]]
        }

    try:
        if client is not None:
            response = await client.post(url, json=payload)
        else:
            async with httpx.AsyncClient(timeout=5.0) as local_client:
                response = await local_client.post(url, json=payload)

        if response.status_code == 200 and response.json().get("ok"):
            return True, "Mensagem enviada com sucesso."

        logger.warning(
            "Falha ao enviar mensagem Telegram (status=%s, body=%s)",
            response.status_code,
            response.text[:250],
        )
        return False, f"Erro retornado pelo Telegram ({response.status_code})."
    except Exception as exc:
        logger.warning("Excecao ao enviar notificacao Telegram: %s", exc)
        return False, "Nao foi possivel conectar a API do Telegram."


async def send_appointment_notifications_batch(
    recipients: list[str],
    text: str,
    wa_url: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> list[tuple[str, bool]]:
    """Dispara as notificacoes em paralelo (ordem do resultado = ordem dos destinatarios)."""

    async def _send(chat_id: str, shared: httpx.AsyncClient) -> tuple[str, bool]:
        ok, _ = await send_telegram_message(
            chat_id,
            text,
            button_label="💬 Chamar cliente no WhatsApp",
            button_url=wa_url,
            client=shared,
        )
        return chat_id, ok

    if not recipients:
        return []
    if client is not None:
        return list(await asyncio.gather(*(_send(c, client) for c in recipients)))
    async with httpx.AsyncClient(timeout=5.0) as local_client:
        return list(await asyncio.gather(*(_send(c, local_client) for c in recipients)))


async def send_notifications_with_timeout(
    recipients: list[str],
    text: str,
    wa_url: str,
    *,
    timeout_seconds: float = 4.0,
) -> list[tuple[str, bool]]:
    """Envia dentro da propria requisicao (no Cloud Run a CPU e cortada apos a resposta).

    Nunca levanta excecao: falha ou lentidao do Telegram nao pode quebrar o agendamento.
    """
    try:
        return await asyncio.wait_for(
            send_appointment_notifications_batch(recipients, text, wa_url),
            timeout=timeout_seconds,
        )
    except TimeoutError:
        logger.warning("Notificacao Telegram excedeu %.1fs; seguindo sem bloquear o agendamento.", timeout_seconds)
    except Exception as exc:  # pragma: no cover - defensivo
        logger.warning("Falha inesperada ao notificar via Telegram: %s", exc)
    return [(chat_id, False) for chat_id in recipients]


def collect_notification_recipients(barbershop: Barbershop, barber: Barber) -> list[str]:
    recipients: list[str] = []
    if barber.telegram_chat_id:
        recipients.append(barber.telegram_chat_id)
    if (
        barbershop.notify_manager_on_all_bookings
        and barbershop.telegram_chat_id
        and barbershop.telegram_chat_id not in recipients
    ):
        recipients.append(barbershop.telegram_chat_id)
    return recipients


async def notify_new_appointment(
    barbershop: Barbershop,
    barber: Barber,
    appointment: Appointment,
    *,
    client: httpx.AsyncClient | None = None,
) -> list[tuple[str, bool]]:
    """Envia notificacao para o barbeiro escolhido e, se habilitado, copia para o gerente."""
    recipients = collect_notification_recipients(barbershop, barber)
    if not recipients:
        return []

    text, wa_url = format_new_appointment_telegram_payload(appointment, barbershop)
    return await send_appointment_notifications_batch(recipients, text, wa_url, client=client)


async def find_chat_id_for_link_token(
    link_token: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> str | None:
    """Procura nos updates recentes do bot por '/start <link_token>' para vincular sem webhook."""
    settings = get_settings()
    if not settings.telegram_bot_token:
        return None

    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/getUpdates"
    try:
        if client is not None:
            response = await client.get(url, params={"limit": 100})
        else:
            async with httpx.AsyncClient(timeout=5.0) as local_client:
                response = await local_client.get(url, params={"limit": 100})

        if response.status_code != 200:
            return None

        data = response.json()
        if not data.get("ok"):
            return None

        expected_prefix = f"/start {link_token}"
        for update in reversed(data.get("result", [])):
            message = update.get("message") or {}
            text = (message.get("text") or "").strip()
            if text == expected_prefix or text.startswith(expected_prefix + " "):
                chat = message.get("chat") or {}
                chat_id = chat.get("id")
                if chat_id is not None:
                    return str(chat_id)
        return None
    except Exception as exc:
        logger.warning("Erro ao consultar getUpdates no Telegram: %s", exc)
        return None


def parse_start_token(text: str | None) -> str | None:
    """Extrai o token de '/start <token>' (aceita '/start@NomeDoBot <token>')."""
    parts = (text or "").strip().split()
    if len(parts) < 2:
        return None
    command = parts[0].split("@", 1)[0]
    if command != "/start":
        return None
    return parts[1]


async def call_bot_api(method: str, payload: dict) -> dict:
    """Chamada generica a Bot API (usada pelo CLI de webhook)."""
    settings = get_settings()
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN nao configurado.")
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/{method}"
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(url, json=payload)
    return response.json()
