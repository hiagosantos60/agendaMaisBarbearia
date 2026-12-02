import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import Barber, Barbershop, User


@dataclass
class AuthContext:
    user: User
    barbershop: Barbershop
    barber: Barber | None

    @property
    def is_manager(self) -> bool:
        return self.user.role == "manager"


def get_client_ip(request: Request) -> str:
    """IP real do cliente sem confiar em valores forjados no X-Forwarded-For.

    Proxies confiaveis (Google Front End do Cloud Run, Firebase Hosting, Caddy) ACRESCENTAM o IP
    que enxergaram ao final do header. Qualquer valor a esquerda pode ter sido enviado pelo proprio
    cliente, entao contamos `trusted_proxy_hops` entradas a partir da direita.
    """
    settings = get_settings()
    direct_ip = request.client.host if request.client else "unknown"

    if settings.client_ip_header:
        value = (request.headers.get(settings.client_ip_header) or "").strip()
        return value or direct_ip

    hops = settings.trusted_proxy_hops
    forwarded = request.headers.get("x-forwarded-for")
    if hops <= 0 or not forwarded:
        return direct_ip

    chain = [item.strip() for item in forwarded.split(",") if item.strip()]
    if not chain:
        return direct_ip
    return chain[max(len(chain) - hops, 0)]


async def get_active_barbershop_by_slug(
    slug: str, db: AsyncSession = Depends(get_db)
) -> Barbershop:
    result = await db.execute(
        select(Barbershop).where(Barbershop.slug == slug.strip().lower())
    )
    barbershop = result.scalar_one_or_none()
    if barbershop is None or not barbershop.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Barbearia nao encontrada ou temporariamente inativa.",
        )
    return barbershop


async def get_current_auth(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    settings = get_settings()
    token = request.cookies.get(settings.cookie_name)

    if not token:
        auth_header = request.headers.get("authorization") or ""
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Faca login para acessar o painel.",
        )

    payload = decode_access_token(token)
    if not payload or "sub" not in payload or "shop_id" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessao expirada. Faca login novamente.",
        )

    try:
        user_id = uuid.UUID(payload["sub"])
        shop_id = uuid.UUID(payload["shop_id"])
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de sessao invalido.",
        ) from exc

    user_result = await db.execute(
        select(User).where(User.id == user_id, User.barbershop_id == shop_id)
    )
    user = user_result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario inativo ou nao encontrado.",
        )

    shop_result = await db.execute(select(Barbershop).where(Barbershop.id == shop_id))
    barbershop = shop_result.scalar_one_or_none()
    if barbershop is None or not barbershop.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso da barbearia temporariamente suspenso.",
        )

    barber_result = await db.execute(
        select(Barber).where(Barber.user_id == user.id, Barber.barbershop_id == shop_id)
    )
    barber = barber_result.scalar_one_or_none()

    return AuthContext(user=user, barbershop=barbershop, barber=barber)


async def require_manager(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
    if not auth.is_manager:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acao permitida apenas para o gerente da barbearia.",
        )
    return auth


async def resolve_managed_barber(
    db: AsyncSession,
    auth: AuthContext,
    requested_barber_id: uuid.UUID | None,
) -> Barber:
    """Resolve o barbeiro alvo respeitando RBAC (barbeiro so acessa a si mesmo)."""
    if not auth.is_manager:
        if auth.barber is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Sua conta nao esta vinculada a um perfil de barbeiro.",
            )
        if requested_barber_id is not None and requested_barber_id != auth.barber.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Voce so pode gerenciar sua propria agenda.",
            )
        return auth.barber

    target_id = requested_barber_id or (auth.barber.id if auth.barber else None)
    if target_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selecione um barbeiro para realizar esta operacao.",
        )

    result = await db.execute(
        select(Barber).where(
            Barber.id == target_id,
            Barber.barbershop_id == auth.barbershop.id,
        )
    )
    barber = result.scalar_one_or_none()
    if barber is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Barbeiro nao encontrado nesta barbearia.",
        )
    return barber
