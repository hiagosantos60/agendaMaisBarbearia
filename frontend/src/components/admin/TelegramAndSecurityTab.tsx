import { useCallback, useEffect, useState } from "react";
import { Ban, CheckCircle2, ExternalLink, Send, Trash2 } from "lucide-react";
import {
  api,
  ApiError,
  AuthMe,
  BarbershopSettings,
  BlockedPhone,
  TelegramLink,
} from "../../api/client";
import { maskBrPhone } from "../../utils/format";
import { ChangePasswordCard } from "./ChangePasswordCard";

interface TelegramAndSecurityTabProps {
  me: AuthMe;
  settings: BarbershopSettings | null;
  onRefresh: () => Promise<void>;
}

export function TelegramAndSecurityTab({
  me,
  settings,
  onRefresh,
}: TelegramAndSecurityTabProps) {
  const isManager = me.role === "manager";
  const [target, setTarget] = useState<"barber" | "barbershop">(
    me.barber_id ? "barber" : "barbershop"
  );
  const [linkInfo, setLinkInfo] = useState<TelegramLink | null>(null);
  const [manualChatId, setManualChatId] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [blockedPhones, setBlockedPhones] = useState<BlockedPhone[]>([]);
  const [newBlockPhone, setNewBlockPhone] = useState("");
  const [newBlockReason, setNewBlockReason] = useState("");

  const loadBlockedPhones = useCallback(async () => {
    try {
      const data = await api.listBlockedPhones();
      setBlockedPhones(data);
    } catch {
      // ignora
    }
  }, []);

  useEffect(() => {
    loadBlockedPhones();
  }, [loadBlockedPhones]);

  const isConnected =
    target === "barbershop"
      ? Boolean(settings?.barbershop_telegram_connected)
      : Boolean(settings?.barber_telegram_connected);

  async function handleGenerateLink() {
    setBusy(true);
    setFeedback(null);
    try {
      const data = await api.createTelegramLinkToken(target, me.barber_id);
      setLinkInfo(data);
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao gerar link.");
    } finally {
      setBusy(false);
    }
  }

  async function handleVerifyLink() {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.verifyTelegramLink(target, me.barber_id);
      setFeedback(res.message);
      setLinkInfo(null);
      await onRefresh();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao verificar vínculo.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveManualChatId(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.setTelegramManualChatId(target, manualChatId.trim(), me.barber_id);
      setManualChatId("");
      setFeedback(res.message);
      await onRefresh();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao salvar Chat ID.");
    } finally {
      setBusy(false);
    }
  }

  async function handleTestTelegram() {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.testTelegram(target, me.barber_id);
      setFeedback(res.message);
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao enviar teste.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAddBlockedPhone(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api.blockPhone({
        phone: newBlockPhone,
        reason: newBlockReason.trim() || undefined,
      });
      setNewBlockPhone("");
      setNewBlockReason("");
      await loadBlockedPhones();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao bloquear telefone.");
    }
  }

  async function handleRemoveBlockedPhone(id: string) {
    try {
      await api.unblockPhone(id);
      await loadBlockedPhones();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao desbloquear.");
    }
  }

  return (
    <div className="space-y-4">
      <section className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-stone-200 space-y-3.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-bold text-sm sm:text-[15px]">
            <Send className="w-4 h-4 text-sky-600" />
            <h2>Avisos Gratuitos no Telegram</h2>
          </div>
          {isConnected && (
            <span className="text-[11px] font-bold text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-full flex items-center gap-1 shrink-0">
              <CheckCircle2 className="w-3.5 h-3.5" /> Conectado
            </span>
          )}
        </div>

        {isManager && me.barber_id && (
          <div className="grid grid-cols-2 gap-2 text-xs font-semibold">
            <button
              type="button"
              onClick={() => {
                setTarget("barber");
                setLinkInfo(null);
              }}
              className={`h-10 rounded-xl border transition ${
                target === "barber"
                  ? "bg-zinc-900 text-white border-zinc-900"
                  : "bg-stone-50 text-zinc-700 border-stone-200"
              }`}
            >
              Meu Telegram (Barbeiro)
            </button>
            <button
              type="button"
              onClick={() => {
                setTarget("barbershop");
                setLinkInfo(null);
              }}
              className={`h-10 rounded-xl border transition ${
                target === "barbershop"
                  ? "bg-zinc-900 text-white border-zinc-900"
                  : "bg-stone-50 text-zinc-700 border-stone-200"
              }`}
            >
              Telegram da Barbearia
            </button>
          </div>
        )}

        <p className="text-xs text-zinc-600 leading-relaxed">
          Receba cada novo agendamento instantaneamente no Telegram (custo R$ 0), já com botão
          para abrir o WhatsApp do cliente em 1 toque.
        </p>

        {!settings?.telegram_bot_configured && (
          <div className="text-xs bg-amber-50 border border-amber-200 text-amber-900 rounded-xl p-3">
            Configure <code>TELEGRAM_BOT_TOKEN</code> e <code>TELEGRAM_BOT_USERNAME</code> no{" "}
            <code>.env</code> do servidor para ativar o envio automático.
          </div>
        )}

        <div className="space-y-2.5">
          <button
            type="button"
            disabled={busy}
            onClick={handleGenerateLink}
            className="w-full h-11 bg-sky-600 hover:bg-sky-500 text-white font-bold rounded-xl text-xs sm:text-sm transition"
          >
            1. Gerar link de conexão com o Bot
          </button>

          {linkInfo && (
            <div className="bg-sky-50 border border-sky-200 rounded-xl p-3.5 space-y-2.5 text-xs">
              {linkInfo.deep_link_url ? (
                <a
                  href={linkInfo.deep_link_url}
                  target="_blank"
                  rel="noreferrer"
                  className="h-10 flex items-center justify-center gap-1.5 bg-white border border-sky-300 text-sky-800 font-bold rounded-xl"
                >
                  <span>Abrir Telegram e tocar em Iniciar</span>
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              ) : (
                <p className="text-sky-900">
                  Envie <code>/start {linkInfo.link_token}</code> no chat do bot no Telegram.
                </p>
              )}

              <button
                type="button"
                disabled={busy}
                onClick={handleVerifyLink}
                className="w-full h-10 bg-zinc-900 text-white font-bold rounded-xl"
              >
                2. Já toquei em Iniciar — Confirmar Vínculo
              </button>
            </div>
          )}

          {isConnected && (
            <button
              type="button"
              disabled={busy}
              onClick={handleTestTelegram}
              className="w-full h-11 bg-emerald-600 hover:bg-emerald-500 text-white font-bold rounded-xl text-xs sm:text-sm transition"
            >
              Enviar Mensagem de Teste
            </button>
          )}
        </div>

        <form
          onSubmit={handleSaveManualChatId}
          className="pt-3 border-t border-stone-100 flex gap-2"
        >
          <input
            type="text"
            placeholder="Ou informe o Chat ID manualmente"
            value={manualChatId}
            onChange={(e) => setManualChatId(e.target.value)}
            className="flex-1 h-10 rounded-xl border border-stone-300 px-3 text-xs sm:text-sm"
          />
          <button
            type="submit"
            disabled={busy || !manualChatId.trim()}
            className="h-10 px-4 rounded-xl bg-stone-200 hover:bg-stone-300 text-zinc-800 font-semibold text-xs transition"
          >
            Salvar
          </button>
        </form>

        {feedback && (
          <p className="text-xs bg-stone-100 border border-stone-200 text-zinc-800 rounded-xl p-3">
            {feedback}
          </p>
        )}
      </section>

      {/* Blacklist de telefones */}
      <section className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-stone-200 space-y-3.5">
        <div className="flex items-center gap-2 font-bold text-sm sm:text-[15px]">
          <Ban className="w-4 h-4 text-red-600" />
          <h2>Telefones Bloqueados (Anti-Spam)</h2>
        </div>

        <form onSubmit={handleAddBlockedPhone} className="space-y-2.5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <input
              type="tel"
              required
              placeholder="(11) 98888-7777"
              value={newBlockPhone}
              onChange={(e) => setNewBlockPhone(maskBrPhone(e.target.value))}
              className="h-11 rounded-xl border border-stone-300 px-3.5 text-sm tabular-nums"
            />
            <input
              type="text"
              placeholder="Motivo (opcional)"
              value={newBlockReason}
              onChange={(e) => setNewBlockReason(e.target.value)}
              className="h-11 rounded-xl border border-stone-300 px-3.5 text-sm"
            />
          </div>
          <button
            type="submit"
            className="w-full h-11 bg-red-600 hover:bg-red-500 text-white font-bold rounded-xl text-sm transition"
          >
            Bloquear Telefone
          </button>
        </form>

        {blockedPhones.length === 0 ? (
          <p className="text-xs text-zinc-400 text-center py-2">Nenhum telefone bloqueado.</p>
        ) : (
          <div className="space-y-2">
            {blockedPhones.map((item) => (
              <div
                key={item.id}
                className="flex items-center justify-between bg-stone-50 border border-stone-200 rounded-xl px-3.5 py-2.5 text-xs"
              >
                <div>
                  <p className="font-semibold text-zinc-800 tabular-nums">{item.phone_display}</p>
                  {item.reason && <p className="text-zinc-500 mt-0.5">{item.reason}</p>}
                </div>
                <button
                  type="button"
                  onClick={() => handleRemoveBlockedPhone(item.id)}
                  className="w-8 h-8 rounded-lg hover:bg-red-50 text-zinc-500 hover:text-red-600 flex items-center justify-center transition"
                  title="Desbloquear"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <ChangePasswordCard />
    </div>
  );
}
