import { Link, Navigate } from "react-router-dom";
import { Calendar, Scissors, ShieldCheck, Smartphone } from "lucide-react";
import { readRememberedSlug, STORAGE_KEYS } from "../utils/format";

function isLaunchedAsPwa(): boolean {
  const fromManifest = new URLSearchParams(window.location.search).get("source") === "pwa";
  const standalone =
    window.matchMedia?.("(display-mode: standalone)").matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true;
  return fromManifest || Boolean(standalone);
}

/** App instalado na tela inicial abre em "/": leva ao painel (ou pagina de agendamento) usado por ultimo. */
function getPwaRedirectTarget(): string | null {
  if (!isLaunchedAsPwa()) return null;
  const adminSlug = readRememberedSlug(STORAGE_KEYS.lastAdminSlug);
  if (adminSlug) return `/${adminSlug}/admin`;
  const publicSlug = readRememberedSlug(STORAGE_KEYS.lastPublicSlug);
  return publicSlug ? `/${publicSlug}` : null;
}

export function HomePage() {
  // <Navigate> (e nao navigate() em layout effect): o BrowserRouter so passa a ouvir o
  // historico depois dos efeitos de layout dos filhos, entao um navigate() ali nao re-renderiza.
  const pwaTarget = getPwaRedirectTarget();
  if (pwaTarget) return <Navigate to={pwaTarget} replace />;

  return (
    <div className="min-h-screen bg-zinc-950 text-stone-100 flex flex-col justify-center px-5 py-10">
      <div className="max-w-md mx-auto w-full space-y-8">
        <div className="text-center space-y-3">
          <div className="w-16 h-16 rounded-2xl bg-amber-600/20 border border-amber-500/40 flex items-center justify-center mx-auto">
            <Scissors className="w-8 h-8 text-amber-400" />
          </div>
          <h1 className="text-3xl font-bold tracking-tight">AgendaBarbearia</h1>
          <p className="text-zinc-400 text-sm">
            Agendamento online mobile-first para barbearias, com agenda por barbeiro e aviso
            instantâneo no Telegram.
          </p>
        </div>

        <div className="bg-zinc-900 border border-zinc-800 rounded-2xl p-5 space-y-4">
          <div className="flex items-start gap-3">
            <Smartphone className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-sm">Agendamento em 30 segundos</p>
              <p className="text-xs text-zinc-400">
                Sem cadastro pro cliente: escolhe barbeiro, serviço, horário, informa nome e
                WhatsApp.
              </p>
            </div>
          </div>
          <div className="flex items-start gap-3">
            <Calendar className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-sm">Painel por Barbeiro + Gerente</p>
              <p className="text-xs text-zinc-400">
                Cada profissional controla sua rotina e bloqueios; o gerente acompanha toda a
                equipe.
              </p>
            </div>
          </div>
          <div className="flex items-start gap-3">
            <ShieldCheck className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-sm">Proteção anti-bot & anti-conflito</p>
              <p className="text-xs text-zinc-400">
                Bloqueio de horários duplicados no banco e camadas gratuitas contra agendamentos
                falsos.
              </p>
            </div>
          </div>
        </div>

        <div className="space-y-3">
          <Link
            to="/barbearia-demo"
            className="block w-full text-center bg-amber-600 hover:bg-amber-500 text-white font-semibold py-3.5 rounded-xl transition"
          >
            Testar Agendamento (Barbearia Demo)
          </Link>
          <Link
            to="/barbearia-demo/admin/login"
            className="block w-full text-center bg-zinc-800 hover:bg-zinc-700 text-stone-100 font-medium py-3 rounded-xl transition text-sm"
          >
            Acessar Painel do Barbeiro / Gerente
          </Link>
        </div>
      </div>
    </div>
  );
}
