from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_client_ip, get_current_auth
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models import Barber, Barbershop, User
from app.schemas.api import AuthMeOut, ChangePasswordRequest, LoginRequest, MessageOut
from app.services.antispam import login_failure_limiter

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _check_login_limits(account_key: str, client_ip: str) -> None:
    settings = get_settings()
    window = settings.login_failure_window_seconds
    for scope, key, max_failures in (
        ("login:account", account_key, settings.login_max_failures_per_account),
        ("login:ip", client_ip, settings.login_max_failures_per_ip),
    ):
        allowed, message = login_failure_limiter.is_allowed(
            scope, key, window_seconds=window, max_per_window=max_failures, daily_max=0
        )
        if not allowed:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=message)


def _record_login_failure(account_key: str, client_ip: str) -> None:
    login_failure_limiter.record("login:account", account_key)
    login_failure_limiter.record("login:ip", client_ip)


@router.post("/login", response_model=AuthMeOut)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    slug = payload.slug.strip().lower()
    email = payload.email.strip().lower()
    account_key = f"{slug}:{email}"
    client_ip = get_client_ip(request)

    # Bloqueia forca bruta antes de gastar CPU com Argon2
    _check_login_limits(account_key, client_ip)

    shop = (
        await db.execute(select(Barbershop).where(Barbershop.slug == slug))
    ).scalar_one_or_none()
    if shop is None or not shop.is_active:
        _record_login_failure(account_key, client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais invalidas ou barbearia inativa.",
        )

    user = (
        await db.execute(
            select(User).where(User.email == email, User.barbershop_id == shop.id)
        )
    ).scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        _record_login_failure(account_key, client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha incorretos.",
        )

    barber = (
        await db.execute(
            select(Barber).where(Barber.user_id == user.id, Barber.barbershop_id == shop.id)
        )
    ).scalar_one_or_none()

    token = create_access_token(
        user_id=str(user.id),
        barbershop_id=str(shop.id),
        role=user.role,
    )
    settings = get_settings()
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.jwt_expire_hours * 3600,
        path="/",
    )

    return AuthMeOut(
        user_id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        barbershop_id=shop.id,
        barbershop_slug=shop.slug,
        barbershop_name=shop.name,
        barber_id=barber.id if barber else None,
        barber_name=barber.name if barber else None,
    )


@router.post("/logout", response_model=MessageOut)
async def logout(response: Response):
    settings = get_settings()
    response.delete_cookie(key=settings.cookie_name, path="/")
    return MessageOut(message="Sessao encerrada.")


@router.get("/me", response_model=AuthMeOut)
async def get_me(auth: AuthContext = Depends(get_current_auth)):
    return AuthMeOut(
        user_id=auth.user.id,
        name=auth.user.name,
        email=auth.user.email,
        role=auth.user.role,
        barbershop_id=auth.barbershop.id,
        barbershop_slug=auth.barbershop.slug,
        barbershop_name=auth.barbershop.name,
        barber_id=auth.barber.id if auth.barber else None,
        barber_name=auth.barber.name if auth.barber else None,
    )


@router.post("/change-password", response_model=MessageOut)
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    account_key = f"change-password:{auth.user.id}"
    client_ip = get_client_ip(request)
    _check_login_limits(account_key, client_ip)

    if not verify_password(payload.current_password, auth.user.password_hash):
        _record_login_failure(account_key, client_ip)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Senha atual incorreta.",
        )
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A nova senha deve ser diferente da atual.",
        )

    auth.user.password_hash = hash_password(payload.new_password)
    await db.commit()
    return MessageOut(message="Senha alterada com sucesso.")
