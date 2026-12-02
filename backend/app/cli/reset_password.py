"""Redefine a senha de qualquer usuario (uso do dono do SaaS, ex: gerente que esqueceu a senha).

Uso:
    python -m app.cli.reset_password --email gerente@barbearia.com
    python -m app.cli.reset_password --email gerente@barbearia.com --password "nova-senha-forte"
"""

import argparse
import asyncio
import getpass
import sys

from sqlalchemy import select

from app.core.database import async_session_factory
from app.core.security import hash_password
from app.models import User

MIN_PASSWORD_LENGTH = 8


async def reset_password(email: str, new_password: str) -> bool:
    async with async_session_factory() as session:
        user = (
            await session.execute(select(User).where(User.email == email.strip().lower()))
        ).scalar_one_or_none()
        if user is None:
            return False
        user.password_hash = hash_password(new_password)
        await session.commit()
        return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Redefine a senha de um usuario do painel.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", help="Nova senha (se omitida, sera pedida no terminal)")
    args = parser.parse_args()

    new_password = args.password
    if not new_password:
        new_password = getpass.getpass("Nova senha: ")
        if new_password != getpass.getpass("Repita a nova senha: "):
            sys.exit("As senhas nao conferem.")
    if len(new_password) < MIN_PASSWORD_LENGTH:
        sys.exit(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.")

    if asyncio.run(reset_password(args.email, new_password)):
        print(f"Senha de {args.email} redefinida com sucesso.")
    else:
        sys.exit(f"Usuario {args.email} nao encontrado.")


if __name__ == "__main__":
    main()
