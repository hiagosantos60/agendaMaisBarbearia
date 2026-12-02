#!/bin/sh
set -e

# Em serverless (Cloud Run) as migracoes rodam fora do container (da sua maquina ou CI),
# para nao pesar no cold start nem disputar entre instancias.
if [ "${RUN_MIGRATIONS_ON_START:-false}" = "true" ]; then
  echo "Aplicando migracoes Alembic..."
  alembic upgrade head
fi

if [ "${SEED_DEMO:-false}" = "true" ]; then
  echo "Garantindo barbearia demo (SEED_DEMO=true)..."
  python -m app.cli.seed --demo
fi

echo "Iniciando servidor FastAPI..."
# O IP real do cliente e resolvido no app (TRUSTED_PROXY_HOPS / CLIENT_IP_HEADER);
# nao usamos --forwarded-allow-ips="*" porque o uvicorn confiaria em X-Forwarded-For forjado.
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
