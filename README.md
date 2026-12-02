# AgendaBarbearia — Micro-SaaS Mobile-First de Agendamento

Sistema SaaS de agendamento de horários para barbearias, projetado para rodar com **custo operacional mínimo** (a partir de **R$ 0** na validação), **fácil de manter** e **pronto para escalar**.

## Principais Recursos

- **Multi-tenant por URL (`/{slug}`):** uma única instância atende dezenas de barbearias (`seusite.com.br/barbearia-x`).
- **Múltiplos Barbeiros + Perfis de Acesso (RBAC):**
  - **Barbeiro (`barber`):** login próprio; vê e gerencia apenas sua agenda, faz encaixes manuais, cancela horários, bloqueia horários/dias/férias, configura sua rotina semanal e conecta seu próprio Telegram.
  - **Gerente (`manager`):** acessa todas as agendas com filtro por barbeiro, cadastra novos barbeiros (já com login próprio), gerencia serviços/preços, cria feriados globais fechando a barbearia inteira e pode também atuar como barbeiro.
- **Cliente sem fricção no celular:** escolhe barbeiro (pula automaticamente se houver apenas 1), serviço, dia/horário, informa **Nome** e **WhatsApp** e recebe tela de confirmação com download `.ics` e botão pronto do WhatsApp (`wa.me`) caso precise remarcar ou cancelar (cancelamento feito exclusivamente pelo barbeiro/gerente).
- **Notificações Gratuitas no Telegram (R$ 0):** usa **1 único bot** para todo o SaaS. Cada agendamento dispara aviso instantâneo no Telegram do barbeiro escolhido (e cópia opcional pro gerente) com botão nativo **"💬 Chamar cliente no WhatsApp"**. Com o webhook ativo, o vínculo acontece no instante em que o barbeiro toca em *Iniciar*.
- **Proteção Anti-Bot em 5 Camadas (R$ 0):**
  1. Cloudflare Turnstile opcional em produção (`TURNSTILE_SITE_KEY` / `TURNSTILE_SECRET_KEY`);
  2. Campo honeypot invisível + token HMAC com tempo mínimo de preenchimento humano;
  3. Rate limit deslizante por IP (conta só agendamentos concluídos; IP lido de forma segura atrás de proxy);
  4. Validação estrita de DDD e celular brasileiro real + limite de agendamentos ativos por telefone;
  5. Lista de bloqueio de telefones abusivos diretamente no painel.
- **Trava Anti-Overbooking no PostgreSQL:** `ExclusionConstraint` (`btree_gist` + `tstzrange`) por `barber_id` impedindo matematicamente qualquer sobreposição de horários (inclusive serviços de durações diferentes como 30 min e 60 min).
- **PWA Instalável:** tanto o barbeiro quanto o gerente podem tocar em *"Adicionar à tela inicial"* no celular; o app instalado abre direto no painel da barbearia usada por último.
- **Fuso horário por barbearia:** Brasília, Amazonas/RR/RO, MT, MS, Acre e Noronha (configurável no painel → Gestão → Barbearia).
- **Contas seguras:** limite de tentativas de login, troca de senha pelo próprio usuário (aba *Conta*), gerente redefine a senha dos barbeiros e o dono do SaaS redefine qualquer senha pelo terminal.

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

O container aplica as migrações Alembic automaticamente e cria a barbearia demo (`SEED_DEMO=true`, já ligado no `.env.example` — **nunca** ligue em produção):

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
  --timezone America/Sao_Paulo \
  --single-barber
```

> Fora do horário de Brasília? Use `--timezone America/Manaus` (AM/RR/RO), `America/Cuiaba` (MT), `America/Campo_Grande` (MS), `America/Rio_Branco` (AC) ou `America/Noronha`. Também dá para trocar depois no painel.

**Gerente esqueceu a senha?** Redefina pelo terminal (pede a senha sem mostrar na tela):

```bash
docker compose exec app python -m app.cli.reset_password --email joao@barbeariadojoao.com
# Cloud Run/Supabase: rode da sua máquina, em backend/, com DATABASE_URL apontando para o Supabase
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
4. **(Produção, recomendado) Ative o webhook** — o vínculo passa a ser instantâneo e não depende do limite de 100 mensagens do `getUpdates`:
   ```bash
   # gere o segredo e coloque em TELEGRAM_WEBHOOK_SECRET (env do servidor) antes
   openssl rand -hex 24
   cd backend
   TELEGRAM_BOT_TOKEN=... TELEGRAM_WEBHOOK_SECRET=... \
     .venv/bin/python -m app.cli.telegram_webhook set --url https://SEU-DOMINIO/api/telegram/webhook
   .venv/bin/python -m app.cli.telegram_webhook info   # confere
   ```
   Em desenvolvimento local (sem URL pública) deixe o webhook desligado: o painel usa o `getUpdates`.
5. No painel do barbeiro ou gerente → aba **Conta** → toque em **"1. Gerar link de conexão"** → toque em **Iniciar** no Telegram → volte e toque em **"2. Confirmar Vínculo"** → clique em **"Enviar Mensagem de Teste"**.

---

## Ativar Cloudflare Turnstile Anti-Bot em Produção (Gratuito)

1. Crie uma conta gratuita na Cloudflare → **Turnstile** → **Add widget** → adicione seu domínio.
2. Copie a *Site Key* e a *Secret Key* para o `.env`:
   ```env
   TURNSTILE_SITE_KEY=0x4AAAAAAA...
   TURNSTILE_SECRET_KEY=0x4AAAAAAA...
   ```
3. O widget passa a ser exibido e validado automaticamente no formulário público. Se o cliente errar algum dado, o desafio é renovado sozinho para a nova tentativa.

---

## Onde Hospedar com Menor Custo

### Caminho 1 — Piloto com Custo R$ 0: Firebase Hosting + Cloud Run + Supabase

```
Cliente / Barbeiro (PWA)
        │
Firebase Hosting (CDN + SSL + domínio)  ── serve o React (frontend/dist)
        │  rewrite /api/**  →  Cloud Run "agenda-api" (mesmo projeto Google)
        ▼
Cloud Run (FastAPI, min 0 / max 1 instância)  ──  Supabase Postgres (pooler 6543)
```

Front e API ficam no **mesmo domínio**, então o login por cookie funciona sem CORS. O cookie se chama `__session` porque é o **único** que o Firebase Hosting repassa ao Cloud Run.

**Por que fica em R$ 0:** o Cloud Run com `--max-instances 1` e CPU cobrada só durante requisições fica muito abaixo da cota grátis mensal com 1–5 barbearias. A imagem é construída no seu Docker (sem Cloud Build), e o Artifact Registry guarda só as 2 últimas imagens (abaixo de 0,5 GB). Variáveis vão como env vars, sem Secret Manager. Telegram, Turnstile e UptimeRobot são gratuitos.

> O Cloud Run exige o projeto Firebase no plano **Blaze** (cartão cadastrado). Dentro da cota não há cobrança. Crie um **alerta de orçamento** de R$ 5 em *Faturamento → Orçamentos e alertas*. O alerta só avisa; o teto real é o `--max-instances 1`.

**Regiões (deixe API e banco juntos):** projeto Supabase novo → Supabase `us-east-1` + Cloud Run `us-east1`, onde o egress de até 1 GiB/mês da América do Norte é gratuito. Se o Supabase já está em São Paulo, use `REGION=southamerica-east1` e troque a região em `frontend/firebase.json`.

**Passo a passo**

1. **Supabase:** crie o projeto e copie em *Connect* a URL do **Transaction pooler** (porta 6543) para o app e a do **Session pooler** (porta 5432) para migrações e backup.
2. **Migrações (da sua máquina):**
   ```bash
   cd backend
   DATABASE_URL="postgresql+psycopg://postgres.REF:SENHA@aws-0-us-east-1.pooler.supabase.com:5432/postgres" \
     .venv/bin/alembic upgrade head
   DATABASE_URL="...mesma URL..." .venv/bin/python -m app.cli.seed --slug ... --name ... # (onboarding)
   ```
   A migração `0004` liga o **RLS** em todas as tabelas, o que fecha a Data API (PostgREST) do Supabase. A API não é afetada porque conecta como dona das tabelas.
3. **Firebase/Google Cloud:** crie o projeto no console do Firebase, ative o Blaze, instale `gcloud` e `firebase-tools` e faça login (`gcloud auth login`, `firebase login`).
4. **API no Cloud Run:**
   ```bash
   cp deploy/env.prod.example.yaml deploy/env.prod.yaml   # preencha (fica fora do git)
   GCP_PROJECT=seu-projeto ./scripts/deploy_api.sh setup  # 1ª vez
   GCP_PROJECT=seu-projeto ./scripts/deploy_api.sh        # a cada nova versão
   ```
5. **Frontend no Firebase Hosting:**
   ```bash
   cd frontend
   cp .firebaserc.example .firebaserc   # coloque o id do projeto
   npm run build && npx firebase-tools deploy --only hosting
   ```
6. **Confira o IP real do cliente:** logado como gerente, abra `https://SEU-DOMINIO/api/admin/diagnostics/client-ip`. O campo `resolved_client_ip` deve ser o seu IP público. Se não for, ajuste `CLIENT_IP_HEADER`/`TRUSTED_PROXY_HOPS` em `deploy/env.prod.yaml` e publique de novo.
7. **Telegram:** ative o webhook (seção acima) com `--url https://SEU-DOMINIO/api/telegram/webhook`.
8. **UptimeRobot (grátis):** monitor HTTP em `https://SEU-DOMINIO/api/health` a cada 5 min. Isso avisa quedas, mantém o Supabase com atividade (o free pausa após 7 dias parado) e quase sempre pega a instância quente (sem cold start).
9. **Backup (o Supabase free não tem backup restaurável):**
   ```bash
   BACKUP_DATABASE_URL="postgresql://postgres.REF:SENHA@aws-0-us-east-1.pooler.supabase.com:5432/postgres" \
     ./scripts/backup_db.sh      # salva em backups/ e apaga os com mais de 30 dias
   ```
   Para automatizar de graça, deixe o repositório do GitHub **privado** e cadastre o secret `BACKUP_DATABASE_URL`. O workflow `.github/workflows/backup.yml` roda todo dia às 03:00. Em repositório público ou sem o secret, ele não executa: o dump tem dados de clientes e um artifact público poderia ser baixado por qualquer pessoa.

**Retenção:** o banco free tem 500 MB, o que comporta centenas de milhares de agendamentos. Não apague histórico cedo; se quiser, rode a limpeza de vez em quando mantendo 2 anos:
```bash
python -m app.cli.cleanup --days 730
```

### Caminho 2 — SaaS Comercial (~R$ 30–40/mês fixo para dezenas de barbearias)
1. Contrate 1 VPS Linux simples (2 vCPU / 2–4 GB RAM — ex.: Hetzner, Contabo, Hostinger VPS) + domínio `.com.br` (~R$ 40/ano no Registro.br).
2. Instale Docker, clone o projeto, preencha `.env` (`APP_ENV=production`, `SEED_DEMO=false`, `SECRET_KEY` gerado com `openssl rand -hex 32`) e suba `docker compose up -d --build`.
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

> **Bônus no Supabase Free Tier:** o ping periódico em `/api/health` executa `SELECT 1` no banco, o que ajuda a manter o projeto ativo. Se mesmo assim o Supabase avisar que vai pausar, basta reativar no painel.

---

## Testes Automatizados

```bash
# Backend (Pytest contra PostgreSQL real + Ruff)
docker compose up -d db   # se a 5432 estiver ocupada: POSTGRES_PORT=5433 docker compose up -d db
docker compose exec db createdb -U postgres agenda_barbearia_test
cd backend
TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/agenda_barbearia_test" .venv/bin/pytest -v
.venv/bin/ruff check app tests

# Frontend (TypeScript + Vite build)
cd frontend
npm run build
```

---

## Histórico de Alterações

### v0.2.0 — 02/12/2026 · Pronto para o piloto com deploy R$ 0

Revisão completa do projeto: 21 problemas corrigidos e deploy preparado para **Firebase Hosting + Cloud Run + Supabase** sem custo. A suíte foi de 16 para **27 testes** (todos passando).

#### Deploy e infraestrutura
- **Cookie de sessão renomeado para `__session`**: é o único cookie que o Firebase Hosting repassa ao Cloud Run. Com o nome antigo, todo acesso ao painel daria 401.
- **Notificações do Telegram enviadas dentro da requisição** (em paralelo, limite de 4 s). No Cloud Run a CPU é cortada depois da resposta, e `BackgroundTasks` podia atrasar ou perder o aviso. Se o Telegram falhar, o agendamento continua valendo.
- **Migrações fora do start do container**: `RUN_MIGRATIONS_ON_START` (padrão `false`; o `docker-compose.yml` liga). Em serverless as migrações rodam da sua máquina, o que evita cold start lento e disputa entre instâncias.
- **Migração `0004_enable_rls`**: liga Row Level Security em todas as tabelas, fechando a Data API (PostgREST) do Supabase. A API não é afetada.
- **`Dockerfile` com estágio `api`** (`docker build --target api`) só com o backend, para o Cloud Run. O padrão continua sendo API + SPA para compose/VPS. O container agora roda como usuário não-root.
- **Compatibilidade com o pooler do Supabase também nas migrações** (`build_connect_args` reaproveitado no `alembic/env.py`).
- **Arquivos de deploy novos**:
  - `frontend/firebase.json` (rewrite `/api/**` → Cloud Run, cache dos assets) e `frontend/.firebaserc.example`;
  - `deploy/env.prod.example.yaml` e `deploy/artifact-cleanup-policy.json` (mantém só 2 imagens);
  - `scripts/deploy_api.sh` (build local, push, `gcloud run deploy` com min 0 / max 1 instância);
  - `scripts/backup_db.sh` e `.github/workflows/backup.yml` (backup diário gratuito; só executa em repositório privado com o secret configurado).
- **`APP_ENV=production`**:
  - recusa subir com a `SECRET_KEY` padrão ou curta;
  - força cookie `Secure`;
  - fecha `/api/docs` e `/openapi.json`.
- **`SEED_DEMO` desligado por padrão** no compose (a demo tem login público). O `.env.example` liga para desenvolvimento.

#### Agendamento público
- **Turnstile renova o desafio após qualquer erro de envio.** O token é de uso único, então o cliente que errava o telefone não conseguia reenviar sem recarregar a página. O botão também espera o desafio ser resolvido.
- **Rate limit por IP conta só agendamentos concluídos** (novo padrão: 5 a cada 15 min, 15 por dia). Telefone digitado errado ou horário recém-ocupado (409) não bloqueiam mais quem está no Wi-Fi da barbearia ou atrás do CGNAT da operadora.
- **Aviso de privacidade (LGPD)** abaixo do botão de confirmar + página `/privacidade` (modelo).
- O refresh da lista de horários após conflito (409) não gera mais erro não tratado.

#### Painel (barbeiro e gerente)
- **Fuso horário por barbearia**: novo campo em *Gestão → Barbearia* (Brasília, AM/RR/RO, MT, MS, Acre, Noronha) e `--timezone` no comando de cadastro. Antes era fixo em São Paulo, e barbearias no Norte e Centro-Oeste ficavam com todos os horários deslocados. O "hoje" da Agenda e dos Bloqueios agora segue o fuso da barbearia, não o do celular.
- **Intervalo entre horários e antecedência mínima** editáveis em *Gestão → Barbearia* (já existiam na API, mas sem tela).
- **Senhas**:
  - cada usuário troca a própria senha na nova aba **Conta**, que substitui a aba "Telegram";
  - o gerente redefine a senha de qualquer barbeiro (ícone de chave em *Gestão → Barbeiros*).
- **Bloquear horário avisa** quantos agendamentos confirmados continuam marcados no período, para cancelar e avisar os clientes.
- **Encaixe manual** sempre começa com um serviço e um barbeiro **ativos** (antes podia gravar um serviço desativado).
- **App instalado (PWA)** abre direto no painel da barbearia usada por último, em vez da página de demonstração (`start_url: "/?source=pwa"`). Ícones PNG 192/512, ícone *maskable* e `apple-touch-icon` adicionados.
- **Telegram com webhook** (`POST /api/telegram/webhook`, protegido por `TELEGRAM_WEBHOOK_SECRET`): o vínculo acontece no instante em que o barbeiro toca em *Iniciar*. O método antigo (`getUpdates`) falhava quando o bot acumulava mais de 100 mensagens em 24 h; continua só como alternativa em desenvolvimento.
- Iniciais do avatar ignoram parênteses ("Carlos (Gerente)" → "CG").

#### Segurança
- **IP real do cliente lido de forma segura**:
  - `CLIENT_IP_HEADER` (header único confiável) ou `TRUSTED_PROXY_HOPS` (conta a partir da direita do `X-Forwarded-For`);
  - antes valia o primeiro valor, que qualquer um pode forjar para burlar o rate limit;
  - removido o `--forwarded-allow-ips="*"` do uvicorn.
- **Diagnóstico de IP** para o gerente: `GET /api/admin/diagnostics/client-ip`.
- **Limite de tentativas de login**: 10 falhas a cada 15 min por conta e 30 por IP. Responde 429 antes de gastar CPU com Argon2.
- **Alertas do frontend com teto global** de 20 por hora, e memória dos limitadores com tamanho máximo. Antes, um atacante podia inundar o seu Telegram e estourar o limite do bot, derrubando as notificações de todas as barbearias.
- O alerta de erro 500 tem timeout de 3 s, para não segurar a resposta.

#### Ferramentas de linha de comando
- `python -m app.cli.reset_password --email ...`: redefine a senha de qualquer usuário (gerente que esqueceu a senha).
- `python -m app.cli.telegram_webhook set|info|delete`: gerencia o webhook do bot.
- `python -m app.cli.seed --timezone ...`. Slugs reservados (`api`, `assets`, `admin`, `privacidade`, `static`, `health`) passam a ser recusados.
- `python -m app.cli.cleanup`: padrão de retenção mudou de 90 para **730 dias**, para não perder histórico.

#### ⚠️ Atenção ao atualizar uma instalação existente
- Todos os usuários logados precisam **entrar de novo** (o cookie mudou de nome).
- Rode `alembic upgrade head` (inclui a `0004`) onde `RUN_MIGRATIONS_ON_START` não estiver ligado.
- Atrás de proxy, revise `TRUSTED_PROXY_HOPS` / `CLIENT_IP_HEADER`.
- Em produção, defina `APP_ENV=production` e uma `SECRET_KEY` própria (`openssl rand -hex 32`).
- Novas senhas (troca e reset) exigem no mínimo 8 caracteres.

---

## O que Falta

### Checklist para colocar o piloto no ar
Os passos dependem das suas contas; os comandos estão em [Caminho 1](#caminho-1--piloto-com-custo-r-0-firebase-hosting--cloud-run--supabase).

- [ ] **Supabase:** criar o projeto (região `us-east-1`, ou São Paulo se já existir) e copiar as URLs do *Transaction pooler* (6543) e do *Session pooler* (5432).
- [ ] **Migrações:** rodar `alembic upgrade head` da sua máquina apontando para o Supabase.
- [ ] **Firebase:** criar o projeto, ativar o plano **Blaze** e criar um **alerta de orçamento** (ex.: R$ 5).
- [ ] **API:** preencher `deploy/env.prod.yaml` (`SECRET_KEY` nova, `DATABASE_URL` do pooler 6543) e rodar `./scripts/deploy_api.sh setup` e `./scripts/deploy_api.sh`.
- [ ] **Frontend:** criar o `frontend/.firebaserc`; se a região não for `us-east1`, ajustar em `frontend/firebase.json`; depois `npm run build && firebase deploy --only hosting`.
- [ ] **IP do cliente:** conferir em `/api/admin/diagnostics/client-ip` que `resolved_client_ip` é o seu IP real. Se não for, ajustar `CLIENT_IP_HEADER`/`TRUSTED_PROXY_HOPS`.
- [ ] **Telegram:** criar o bot no @BotFather, definir `TELEGRAM_WEBHOOK_SECRET` e rodar `telegram_webhook set`.
- [ ] **Turnstile:** criar as chaves na Cloudflare e preencher `TURNSTILE_SITE_KEY`/`TURNSTILE_SECRET_KEY`. É a principal defesa anti-bot.
- [ ] **Monitoramento:** criar o monitor no UptimeRobot em `/api/health` (5 min) e preencher `ADMIN_ALERT_TELEGRAM_CHAT_ID`.
- [ ] **Backup:** o repositório no GitHub está **público** hoje. Torne-o privado e cadastre o secret `BACKUP_DATABASE_URL` para o backup diário automático, ou rode `scripts/backup_db.sh` na sua máquina. O workflow não executa em repositório público, para não expor dados de clientes.
- [ ] **Privacidade:** revisar o texto de `/privacidade` (`frontend/src/pages/PrivacyPage.tsx`).
- [ ] **Primeira barbearia:** cadastrar com `seed --timezone ...`, entregar o link e pedir para o gerente trocar a senha na aba **Conta**.
- [ ] *(Opcional)* domínio próprio no Firebase Hosting. O `.web.app` já funciona.

### Limitações conhecidas (aceitáveis no piloto)
- **Rate limit e alertas ficam em memória.** São consistentes com 1 instância (`--max-instances 1`) e zeram quando o Cloud Run desliga por ociosidade. Com mais instâncias, mover para o Postgres.
- **A URL direta `*.run.app` é pública**, então quem a descobrir pode forjar o header de IP. Por isso o Turnstile deve estar ligado em produção.
- **Trocar a senha não derruba sessões abertas.** O token vale até expirar (14 dias).
- **Cold start de 2 a 4 s** depois de um tempo parado (o ping do UptimeRobot reduz isso).
- **Não há "esqueci minha senha" por e-mail.** O gerente redefine as senhas dos barbeiros; você redefine a do gerente pelo terminal.
- **Bloquear horário só avisa sobre os agendamentos existentes**; não os cancela automaticamente.
- **O encaixe manual não valida o horário de funcionamento** (intencional: é para encaixes fora da rotina).
- **O mesmo e-mail não pode ter login em duas barbearias.**
- **A limpeza de histórico (`app.cli.cleanup`) não é agendada.** Rode manualmente quando quiser.

### Roadmap (depois do piloto)
**Produto (o que faz a barbearia pagar mais):**
1. Lembrete automático para o cliente (WhatsApp Cloud API), o que mais reduz faltas.
2. Push no celular do barbeiro via Firebase Cloud Messaging (grátis; alternativa ao Telegram).
3. Cliente cancelar ou remarcar sozinho pelo link da confirmação, com antecedência mínima.
4. Relatórios: faturamento por barbeiro, taxa de falta, comissão.
5. Página personalizada (logo, cores, fotos) e preview bonito ao compartilhar no WhatsApp/Instagram.
6. Sinal via Pix para horários disputados; fidelidade ou "clube" de assinatura do cliente.

**Negócio:** cadastro self-service com trial, cobrança recorrente (Asaas / Efí / Mercado Pago) ativando e suspendendo a barbearia por webhook (`is_active`), termos de uso.

**Técnico:**
- rate limit no Postgres (várias instâncias);
- revogação de sessão ao trocar senha;
- CI no GitHub Actions rodando testes e lint a cada push;
- testes automatizados do frontend.

# agendaMaisBarbearia
