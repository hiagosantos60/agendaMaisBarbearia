# AgendaBarbearia — Micro-SaaS Mobile-First de Agendamento

Sistema SaaS de agendamento de horários para barbearias, projetado para rodar com **custo operacional mínimo** (a partir de **R$ 0** na validação), **fácil de manter** e **pronto para escalar**.

## Principais Recursos

- **Multi-tenant por URL (`/{slug}`):** uma única instância atende dezenas de barbearias (`seusite.com.br/barbearia-x`).
- **Múltiplos Barbeiros + Perfis de Acesso (RBAC):**
  - **Barbeiro (`barber`):** login próprio; vê e gerencia apenas sua agenda, faz encaixes manuais, cancela horários, bloqueia horários/dias/férias, configura sua rotina semanal e conecta seu próprio Telegram.
  - **Gerente (`manager`):** acessa todas as agendas com filtro por barbeiro, cadastra novos barbeiros (já com login próprio), gerencia serviços/preços, cria feriados globais fechando a barbearia inteira e pode também atuar como barbeiro.
- **Cliente sem fricção no celular:** escolhe barbeiro (pula automaticamente se houver apenas 1), serviço, dia/horário, informa **Nome** e **WhatsApp** e recebe tela de confirmação com download `.ics` e botão pronto do WhatsApp (`wa.me`) caso precise remarcar ou cancelar (cancelamento feito exclusivamente pelo barbeiro/gerente).
- **Notificações Gratuitas no Telegram (R$ 0):** usa **1 único bot** para todo o SaaS. Cada agendamento dispara aviso instantâneo no Telegram do barbeiro escolhido (e cópia opcional pro gerente) com botão nativo **"💬 Chamar cliente no WhatsApp"**.
- **Proteção Anti-Bot em 5 Camadas (R$ 0):**
  1. Cloudflare Turnstile opcional em produção (`TURNSTILE_SITE_KEY` / `TURNSTILE_SECRET_KEY`);
  2. Campo honeypot invisível + token HMAC com tempo mínimo de preenchimento humano;
  3. Rate limit deslizante por IP (janela curta + teto diário);
  4. Validação estrita de DDD e celular brasileiro real + limite de agendamentos ativos por telefone;
  5. Lista de bloqueio de telefones abusivos diretamente no painel.
- **Trava Anti-Overbooking no PostgreSQL:** `ExclusionConstraint` (`btree_gist` + `tstzrange`) por `barber_id` impedindo matematicamente qualquer sobreposição de horários (inclusive serviços de durações diferentes como 30 min e 60 min).
- **PWA Instalável:** tanto o barbeiro quanto o gerente podem tocar em *"Adicionar à tela inicial"* no celular para usar o painel em tela cheia sem pagar taxas de lojas de aplicativos.

---

## Stack Técnica

- **Backend:** Python 3.12+ • FastAPI • SQLAlchemy 2.0 (async) • Alembic • PostgreSQL (`psycopg` v3) • Argon2 (`pwdlib`) • JWT em cookie `HttpOnly`
- **Frontend:** React 18 • Vite • TypeScript • Tailwind CSS • PWA (`manifest.webmanifest`)
- **Empacotamento:** `Dockerfile` multi-stage único (FastAPI serve a API `/api/*` e o SPA compilado)

---

## Como Rodar Localmente

### Opção 1 — Docker Compose (mais simples)

```bash
cp .env.example .env
docker compose up --build
```

O container aplica as migrações Alembic automaticamente e cria a barbearia demo (`SEED_DEMO=true`):

- **Tela pública de agendamento:** `http://localhost:8000/barbearia-demo`
- **Login do painel (Gerente/Barbeiro):** `http://localhost:8000/barbearia-demo/admin/login`
  - Gerente: `gerente@barbearia-demo.com` / `gerente123`
  - Barbeiro: `barbeiro@barbearia-demo.com` / `barbeiro123`
- **Docs da API:** `http://localhost:8000/api/docs`

### Opção 2 — Desenvolvimento Local (sem Docker)

1. Crie um banco PostgreSQL (`agenda_barbearia`) e configure `DATABASE_URL` no `.env`.
2. Backend:
   ```bash
   cd backend
   python3 -m venv .venv
   .venv/bin/pip install -e ".[dev]"
   .venv/bin/alembic upgrade head
   .venv/bin/python -m app.cli.seed --demo
   .venv/bin/uvicorn app.main:app --reload --port 8000
   ```
3. Frontend (em outro terminal):
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Acesse `http://localhost:5173/barbearia-demo`.

---

## Como Cadastrar uma Nova Barbearia (Onboarding SaaS)

Sem precisar de tela de cobrança para os primeiros clientes (cobre via Pix mensal e controle via `barbershops.is_active`), crie uma nova barbearia em 1 comando:

```bash
docker compose exec app python -m app.cli.seed \
  --slug barbearia-do-joao \
  --name "Barbearia do João" \
  --whatsapp 11988887777 \
  --address "Av. Principal, 450" \
  --manager-name "João" \
  --manager-email "joao@barbeariadojoao.com" \
  --manager-password "senha-forte-aqui" \
  --single-barber
```

Entregue ao cliente:
- Link para colocar na bio do Instagram/WhatsApp: `https://seudominio.com.br/barbearia-do-joao`
- Link do painel: `https://seudominio.com.br/barbearia-do-joao/admin/login`

---

## Configurar Notificações Gratuitas no Telegram (2 minutos)

1. No Telegram, abra o **@BotFather** e envie `/newbot`.
2. Escolha um nome (ex.: `AgendaBarbearia Notificações`) e um username terminando em `bot` (ex.: `SuaAgendaBarbeariaBot`).
3. Copie o token gerado e preencha no `.env`:
   ```env
   TELEGRAM_BOT_TOKEN=123456789:ABC...
   TELEGRAM_BOT_USERNAME=SuaAgendaBarbeariaBot
   ```
4. No painel do barbeiro ou gerente → aba **Telegram** → toque em **"1. Gerar link de conexão"** → toque em **Iniciar** no Telegram → volte e toque em **"2. Confirmar Vínculo"** → clique em **"Enviar Mensagem de Teste"**.

---

## Ativar Cloudflare Turnstile Anti-Bot em Produção (Gratuito)

1. Crie uma conta gratuita na Cloudflare → **Turnstile** → **Add widget** → adicione seu domínio.
2. Copie a *Site Key* e a *Secret Key* para o `.env`:
   ```env
   TURNSTILE_SITE_KEY=0x4AAAAAAA...
   TURNSTILE_SECRET_KEY=0x4AAAAAAA...
   ```
3. O widget passa a ser exibido e validado automaticamente no formulário público.

---

## Onde Hospedar com Menor Custo

### Caminho 1 — Validação com Custo R$ 0/mês (Supabase ou Neon)
- **Banco PostgreSQL:** **Supabase** (500 MB free tier, suporta `btree_gist`) ou **Neon**.
  - **Dica para Supabase:** copie a URL do **Session Pooler** (porta `5432`, IPv4) ou **Transaction Pooler** (porta `6543` — o backend já desativa `prepare_threshold` automaticamente para PgBouncer).
  - Para manter o banco sempre enxuto com janela de retenção de 3 meses:
    ```bash
    python -m app.cli.cleanup --days 90
    ```
- **Container Docker:** **Render** / **Koyeb** / **Oracle Cloud Always Free**.
- Configure `DATABASE_URL` (o sistema converte `postgres://` automaticamente para `postgresql+psycopg://`), `SECRET_KEY`, `COOKIE_SECURE=true` e `SEED_DEMO=false`.
- *Observação:* tiers gratuitos de PaaS como Render hibernam após inatividade (cold start de ~30s na primeira abertura), e o Supabase free pausa após 7 dias sem nenhuma query. Para uso comercial sem cold start, migre para o Caminho 2 assim que fechar o 1º cliente pagante.

### Caminho 2 — SaaS Comercial (~R$ 30–40/mês fixo para dezenas de barbearias)
1. Contrate 1 VPS Linux simples (2 vCPU / 2–4 GB RAM — ex.: Hetzner, Contabo, Hostinger VPS) + domínio `.com.br` (~R$ 40/ano no Registro.br).
2. Instale Docker, clone o projeto, preencha `.env` (`COOKIE_SECURE=true`, `SECRET_KEY` gerado com `openssl rand -hex 32`) e suba `docker compose up -d --build`.
3. Coloque o **Caddy** na frente usando `Caddyfile.example` para HTTPS automático gratuito (Let's Encrypt).
4. Configure backup diário automático do Postgres via cron:
   ```bash
   0 3 * * * docker compose -f /opt/agendaBarbearia/docker-compose.yml exec -T db pg_dump -U postgres agenda_barbearia | gzip > /opt/backups/agenda-$(date +\%F).sql.gz
   ```

---

## Monitoramento e Alertas de Queda (Backend + Frontend — Custo R$ 0)

O sistema já vem com **duas camadas gratuitas de monitoramento** avisando direto no seu Telegram:

### 1. Erros internos (Backend 500, queda do Banco ou crash JS no Frontend)
Preencha seu `chat_id` pessoal no `.env` (o mesmo bot gratuito do `@BotFather`):
```env
ADMIN_ALERT_TELEGRAM_CHAT_ID=seu_chat_id_aqui
```
Com isso, você recebe alerta automático no Telegram (com cooldown de 5 min contra flood) se:
- Qualquer rota da API gerar erro `500`;
- O PostgreSQL/Supabase falhar no `/api/health`;
- Algum cliente ou barbeiro sofrer um erro JavaScript não tratado ou falha de renderização React (reportado automaticamente para `POST /api/monitoring/client-error`).

### 2. Queda total do servidor / VPS / Render / Supabase (Monitor Externo R$ 0)
Como um servidor offline não consegue avisar que caiu, cadastre **2 monitores gratuitos** no **UptimeRobot**, **Better Stack** ou **Healthchecks.io** (integração nativa com Telegram):
1. **Monitor Backend + Banco:** `GET https://seudominio.com.br/api/health` a cada 5 minutos (retorna `200` com latência do Postgres ou `503` se o banco ou frontend falhar).
2. **Monitor Frontend (SPA):** `GET https://seudominio.com.br/barbearia-demo` verificando palavra-chave `"AgendaBarbearia"`.

> **Bônus no Supabase Free Tier:** o ping periódico em `/api/health` executa `SELECT 1` no banco, o que também evita que o Supabase Free Tier pause seu projeto por inatividade após 7 dias!

---

## Testes Automatizados

```bash
# Backend (Pytest contra PostgreSQL real + Ruff)
cd backend
TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/agenda_barbearia_test" .venv/bin/pytest -v
.venv/bin/ruff check app tests

# Frontend (TypeScript + Vite build)
cd frontend
npm run build
```
# agendaMaisBarbearia
