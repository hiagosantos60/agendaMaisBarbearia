#!/usr/bin/env bash
# Deploy da API no Cloud Run dentro do free tier (build local, sem Cloud Build).
#
#   GCP_PROJECT=meu-projeto ./scripts/deploy_api.sh setup    # 1a vez: APIs, repositorio e limpeza de imagens
#   GCP_PROJECT=meu-projeto ./scripts/deploy_api.sh          # build + push + deploy
#
# Variaveis opcionais: REGION (padrao us-east1), SERVICE (agenda-api), REPO (agenda), ENV_FILE.
set -euo pipefail

: "${GCP_PROJECT:?Defina GCP_PROJECT (id do projeto Firebase/Google Cloud)}"
REGION="${REGION:-us-east1}"
SERVICE="${SERVICE:-agenda-api}"
REPO="${REPO:-agenda}"
ENV_FILE="${ENV_FILE:-deploy/env.prod.yaml}"
REGISTRY="${REGION}-docker.pkg.dev"

cd "$(dirname "$0")/.."

if [ "${1:-deploy}" = "setup" ]; then
  gcloud services enable run.googleapis.com artifactregistry.googleapis.com --project "$GCP_PROJECT"
  gcloud artifacts repositories create "$REPO" \
    --project "$GCP_PROJECT" --location "$REGION" --repository-format docker \
    --description "Imagens da API AgendaBarbearia" || true
  # Mantem so as 2 imagens mais recentes (fica abaixo dos 0,5 GB gratis)
  gcloud artifacts repositories set-cleanup-policies "$REPO" \
    --project "$GCP_PROJECT" --location "$REGION" \
    --policy deploy/artifact-cleanup-policy.json --no-dry-run
  gcloud auth configure-docker "$REGISTRY" --quiet
  echo "Setup concluido. Agora: GCP_PROJECT=$GCP_PROJECT ./scripts/deploy_api.sh"
  exit 0
fi

if [ ! -f "$ENV_FILE" ]; then
  echo "Crie $ENV_FILE a partir de deploy/env.prod.example.yaml" >&2
  exit 1
fi

TAG="$(date +%Y%m%d-%H%M%S)"
IMAGE="${REGISTRY}/${GCP_PROJECT}/${REPO}/api:${TAG}"

docker build --target api --platform linux/amd64 -t "$IMAGE" .
docker push "$IMAGE"

# Flags R$ 0: escala a zero, no maximo 1 instancia (limita custo em caso de abuso),
# CPU cobrada so durante requisicoes.
gcloud run deploy "$SERVICE" \
  --project "$GCP_PROJECT" \
  --region "$REGION" \
  --image "$IMAGE" \
  --env-vars-file "$ENV_FILE" \
  --min-instances 0 \
  --max-instances 1 \
  --cpu 1 \
  --memory 512Mi \
  --concurrency 40 \
  --cpu-throttling \
  --timeout 30 \
  --allow-unauthenticated

echo "API publicada: ${SERVICE} (${REGION}). Agora: cd frontend && npm run build && firebase deploy --only hosting"
