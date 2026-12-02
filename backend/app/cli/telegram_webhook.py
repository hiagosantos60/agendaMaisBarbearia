"""Configura o webhook do bot do Telegram (vinculo instantaneo ao tocar em Iniciar).

Uso (com TELEGRAM_BOT_TOKEN e TELEGRAM_WEBHOOK_SECRET no ambiente):
    python -m app.cli.telegram_webhook set --url https://seudominio.com.br/api/telegram/webhook
    python -m app.cli.telegram_webhook info
    python -m app.cli.telegram_webhook delete
"""

import argparse
import asyncio
import json
import sys

from app.core.config import get_settings
from app.services.telegram import call_bot_api


async def _run(args: argparse.Namespace) -> dict:
    settings = get_settings()
    if args.action == "set":
        if not settings.telegram_webhook_secret:
            sys.exit("Defina TELEGRAM_WEBHOOK_SECRET (ex: openssl rand -hex 24) antes de ativar o webhook.")
        return await call_bot_api(
            "setWebhook",
            {
                "url": args.url,
                "secret_token": settings.telegram_webhook_secret,
                "allowed_updates": ["message"],
                "drop_pending_updates": True,
            },
        )
    if args.action == "delete":
        return await call_bot_api("deleteWebhook", {"drop_pending_updates": True})
    return await call_bot_api("getWebhookInfo", {})


def main() -> None:
    parser = argparse.ArgumentParser(description="Gerencia o webhook do bot do Telegram.")
    parser.add_argument("action", choices=["set", "delete", "info"])
    parser.add_argument("--url", help="URL publica HTTPS de /api/telegram/webhook (obrigatoria no set)")
    args = parser.parse_args()
    if args.action == "set" and not args.url:
        parser.error("--url e obrigatorio para 'set'")

    result = asyncio.run(_run(args))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if not result.get("ok"):
        sys.exit(1)


if __name__ == "__main__":
    main()
