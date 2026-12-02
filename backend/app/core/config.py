from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DEV_SECRET_KEY = "dev-secret-key-change-me-in-production-32b"


def normalize_database_url(url: str) -> str:
    """Normaliza URLs postgres:// ou postgresql:// (comuns no Neon/Render/Supabase) para psycopg v3."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+psycopg" not in url:
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AgendaBarbearia"
    # "production" ativa as travas de seguranca (SECRET_KEY obrigatoria, cookie Secure, docs fechados)
    app_env: Literal["dev", "production"] = "dev"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/agenda_barbearia"
    secret_key: str = DEFAULT_DEV_SECRET_KEY
    app_base_url: str = "http://localhost:8000"

    # Telegram Bot unico para todo o SaaS
    telegram_bot_token: str = ""
    telegram_bot_username: str = ""
    # Segredo enviado pelo Telegram no header X-Telegram-Bot-Api-Secret-Token (vazio = webhook desligado)
    telegram_webhook_secret: str = ""
    # Seu chat_id pessoal (dono do SaaS) para receber alertas de queda/erro no backend e frontend
    admin_alert_telegram_chat_id: str = ""
    alert_cooldown_seconds: int = 300
    frontend_alerts_max_per_hour: int = 20

    # Cloudflare Turnstile (opcional — recomendado em producao)
    turnstile_site_key: str = ""
    turnstile_secret_key: str = ""

    # Sessao / cookies / CORS
    # "__session" e o unico cookie que o Firebase Hosting repassa para o Cloud Run
    cookie_name: str = "__session"
    cookie_secure: bool = False
    jwt_expire_hours: int = 24 * 14  # 14 dias logado no PWA do celular
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    static_dir: str = ""

    # IP real do cliente atras de proxies (Cloud Run / Firebase Hosting / Caddy)
    # client_ip_header: header unico confiavel com o IP do cliente (ex: "fastly-client-ip"); vazio = usa X-Forwarded-For
    client_ip_header: str = ""
    # Quantos proxies confiaveis ACRESCENTAM entradas ao X-Forwarded-For (o IP real e o N-esimo a partir da direita).
    # 0 = ignora X-Forwarded-For e usa o IP da conexao direta.
    trusted_proxy_hops: int = 1

    # Anti-bot
    min_form_fill_seconds: float = 2.0
    max_form_token_age_seconds: int = 1800
    rate_limit_window_seconds: int = 900  # 15 min
    rate_limit_max_per_window: int = 5  # agendamentos concluidos por IP na janela
    rate_limit_daily_max: int = 15  # agendamentos concluidos por IP em 24h

    # Protecao contra forca bruta no login (contando apenas tentativas que falharam)
    login_max_failures_per_account: int = 10
    login_max_failures_per_ip: int = 30
    login_failure_window_seconds: int = 900

    @field_validator("database_url")
    @classmethod
    def _normalize_db_url(cls, value: str) -> str:
        return normalize_database_url(value)

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> "Settings":
        if self.app_env == "production":
            if self.secret_key == DEFAULT_DEV_SECRET_KEY or len(self.secret_key) < 32:
                raise ValueError(
                    "APP_ENV=production exige SECRET_KEY propria com 32+ caracteres "
                    "(gere com: openssl rand -hex 32)."
                )
            self.cookie_secure = True
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def turnstile_enabled(self) -> bool:
        return bool(self.turnstile_site_key and self.turnstile_secret_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
