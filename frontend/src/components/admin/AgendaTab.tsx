import { useCallback, useEffect, useState } from "react";
import {
  Ban,
  Check,
  MessageCircle,
  Plus,
  RefreshCw,
  UserX,
  X,
} from "lucide-react";
import {
  AdminAppointment,
  AdminBarber,
  AdminService,
  api,
  ApiError,
  AuthMe,
} from "../../api/client";
import {
  addDaysIsoLocal,
  formatIsoDateShort,
  formatPrice,
  getTodayIsoInTz,
  maskBrPhone,
} from "../../utils/format";

interface AgendaTabProps {
  me: AuthMe;
  barbers: AdminBarber[];
  services: AdminService[];
  timezone?: string | null;
}

const STATUS_META: Record<
  AdminAppointment["status"],
  { label: string; badgeClass: string }
> = {
  confirmed: { label: "Confirmado", badgeClass: "bg-emerald-100 text-emerald-800" },
  completed: { label: "Concluído", badgeClass: "bg-blue-100 text-blue-800" },
  no_show: { label: "Faltou", badgeClass: "bg-amber-100 text-amber-800" },
  cancelled: { label: "Cancelado", badgeClass: "bg-zinc-200 text-zinc-600" },
};

export function AgendaTab({ me, barbers, services, timezone }: AgendaTabProps) {
  const isManager = me.role === "manager";
  const today = getTodayIsoInTz(timezone);
  const activeBarbers = barbers.filter((b) => b.is_active);
  const activeServices = services.filter((s) => s.is_active);
  const defaultManualBarberId =
    (me.barber_id && activeBarbers.some((b) => b.id === me.barber_id) ? me.barber_id : "") ||
    activeBarbers[0]?.id ||
    "";

  const [rangeMode, setRangeMode] = useState<"today" | "tomorrow" | "week">("today");
  const [filterBarberId, setFilterBarberId] = useState<string>("");
  const [appointments, setAppointments] = useState<AdminAppointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState<string | null>(null);

  // Modal de encaixe manual
  const [showManualModal, setShowManualModal] = useState(false);
  const [manualBarberId, setManualBarberId] = useState<string>(defaultManualBarberId);
  const [manualServiceId, setManualServiceId] = useState<string>(activeServices[0]?.id || "");
  const [manualDate, setManualDate] = useState(today);
  const [manualTime, setManualTime] = useState("10:00");
  const [manualName, setManualName] = useState("");
  const [manualPhone, setManualPhone] = useState("");
  const [manualNotes, setManualNotes] = useState("");
  const [savingManual, setSavingManual] = useState(false);
  const [manualError, setManualError] = useState<string | null>(null);

  // O valor do select sempre precisa ser um barbeiro/servico ATIVO (o select so lista ativos)
  useEffect(() => {
    if (!activeBarbers.some((b) => b.id === manualBarberId) && defaultManualBarberId) {
      setManualBarberId(defaultManualBarberId);
    }
    if (!activeServices.some((s) => s.id === manualServiceId) && activeServices[0]?.id) {
      setManualServiceId(activeServices[0].id);
    }
  }, [activeBarbers, activeServices, defaultManualBarberId, manualBarberId, manualServiceId]);

  const loadAppointments = useCallback(async () => {
    setLoading(true);
    try {
      const start = rangeMode === "tomorrow" ? addDaysIsoLocal(today, 1) : today;
      const end = rangeMode === "week" ? addDaysIsoLocal(today, 6) : start;
      const data = await api.listAppointments({
        start_date: start,
        end_date: end,
        barber_id: isManager && filterBarberId ? filterBarberId : undefined,
      });
      setAppointments(data);
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao carregar agenda.");
    } finally {
      setLoading(false);
    }
  }, [rangeMode, filterBarberId, isManager, today]);

  useEffect(() => {
    loadAppointments();
  }, [loadAppointments]);

  async function handleStatusChange(
    appt: AdminAppointment,
    status: AdminAppointment["status"]
  ) {
    if (
      status === "cancelled" &&
      !window.confirm(`Cancelar o horário de ${appt.customer_name} às ${appt.local_time}?`)
    ) {
      return;
    }
    try {
      await api.updateAppointmentStatus(appt.id, status);
      await loadAppointments();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Não foi possível atualizar.");
    }
  }

  async function handleBlockPhone(appt: AdminAppointment) {
    if (
      !window.confirm(
        `Bloquear o telefone ${appt.customer_phone_display} (${appt.customer_name}) para impedir novos agendamentos online?`
      )
    ) {
      return;
    }
    try {
      await api.blockPhone({
        phone: appt.customer_phone,
        reason: `Bloqueado via agenda (${appt.customer_name})`,
      });
      setFeedback(`Telefone ${appt.customer_phone_display} adicionado à lista de bloqueio.`);
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao bloquear telefone.");
    }
  }

  async function handleCreateManual(e: React.FormEvent) {
    e.preventDefault();
    setManualError(null);
    setSavingManual(true);
    try {
      await api.createManualAppointment({
        barber_id: isManager ? manualBarberId : me.barber_id,
        service_id: manualServiceId,
        starts_at: `${manualDate}T${manualTime}:00`,
        customer_name: manualName.trim(),
        customer_phone: manualPhone,
        notes: manualNotes.trim() || undefined,
      });
      setShowManualModal(false);
      setManualName("");
      setManualPhone("");
      setManualNotes("");
      setFeedback("Encaixe registrado com sucesso!");
      await loadAppointments();
    } catch (err) {
      setManualError(err instanceof ApiError ? err.message : "Erro ao criar encaixe.");
    } finally {
      setSavingManual(false);
    }
  }

  const activeCount = appointments.filter((a) => a.status === "confirmed").length;

  return (
    <div className="space-y-4">
      {/* Barra de periodo + acoes */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex bg-stone-200/80 p-1 rounded-xl text-xs font-semibold">
          {[
            { id: "today", label: "Hoje" },
            { id: "tomorrow", label: "Amanhã" },
            { id: "week", label: "7 dias" },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setRangeMode(item.id as "today" | "tomorrow" | "week")}
              className={`h-8 px-3 rounded-lg transition ${
                rangeMode === item.id
                  ? "bg-white text-zinc-900 shadow-sm"
                  : "text-zinc-600 hover:text-zinc-900"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={loadAppointments}
            className="w-10 h-10 rounded-xl bg-white border border-stone-200 text-zinc-600 hover:text-zinc-900 flex items-center justify-center transition"
            title="Atualizar"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
          </button>
          <button
            type="button"
            onClick={() => setShowManualModal(true)}
            className="h-10 flex items-center gap-1.5 bg-amber-600 hover:bg-amber-500 text-white text-xs font-bold px-4 rounded-xl shadow-sm transition"
          >
            <Plus className="w-4 h-4" />
            <span>Encaixe</span>
          </button>
        </div>
      </div>

      {/* Filtro por barbeiro (somente Gerente) */}
      {isManager && barbers.length > 0 && (
        <div className="flex gap-2 overflow-x-auto no-scrollbar pb-0.5">
          <button
            type="button"
            onClick={() => setFilterBarberId("")}
            className={`h-8 px-3.5 rounded-full text-xs font-semibold border shrink-0 transition ${
              filterBarberId === ""
                ? "bg-zinc-900 text-white border-zinc-900"
                : "bg-white text-zinc-700 border-stone-200 hover:border-stone-300"
            }`}
          >
            Todos ({barbers.length})
          </button>
          {barbers.map((b) => (
            <button
              key={b.id}
              type="button"
              onClick={() => setFilterBarberId(b.id)}
              className={`h-8 px-3.5 rounded-full text-xs font-semibold border shrink-0 transition ${
                filterBarberId === b.id
                  ? "bg-zinc-900 text-white border-zinc-900"
                  : "bg-white text-zinc-700 border-stone-200 hover:border-stone-300"
              }`}
            >
              {b.name}
            </button>
          ))}
        </div>
      )}

      {feedback && (
        <div className="bg-amber-50 border border-amber-200 text-amber-900 text-xs rounded-xl px-3.5 py-2.5 flex items-center justify-between gap-2">
          <span>{feedback}</span>
          <button type="button" onClick={() => setFeedback(null)}>
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      <div className="text-xs text-zinc-500 font-medium px-0.5">
        {activeCount} agendamento(s) confirmado(s) no período
      </div>

      {loading ? (
        <div className="bg-white rounded-2xl p-8 text-center text-sm text-zinc-400 border border-stone-200">
          Carregando agendamentos...
        </div>
      ) : appointments.length === 0 ? (
        <div className="bg-white rounded-2xl p-8 text-center space-y-1.5 border border-dashed border-stone-300">
          <p className="text-sm font-semibold text-zinc-700">Nenhum agendamento neste período</p>
          <p className="text-xs text-zinc-500">
            Novos horários marcados pelo link ou encaixes manuais aparecerão aqui.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {appointments.map((appt) => {
            const meta = STATUS_META[appt.status];
            return (
              <div
                key={appt.id}
                className={`bg-white rounded-2xl p-4 shadow-sm border ${
                  appt.status === "cancelled"
                    ? "border-stone-200 opacity-65"
                    : "border-stone-200/90"
                } space-y-3`}
              >
                <div className="flex items-start justify-between gap-3">
                  {/* Coluna de horario a esquerda para leitura instantanea */}
                  <div className="flex items-start gap-3.5 min-w-0">
                    <div className="w-14 shrink-0 text-center bg-stone-50 border border-stone-200 rounded-xl py-2">
                      <p className="text-sm font-extrabold text-zinc-900 tabular-nums leading-none">
                        {appt.local_time}
                      </p>
                      <p className="text-[11px] text-zinc-500 font-medium mt-1 tabular-nums leading-none">
                        {formatIsoDateShort(appt.local_date)}
                      </p>
                    </div>

                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <p className="font-bold text-sm text-zinc-900 truncate">
                          {appt.customer_name}
                        </p>
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${meta.badgeClass}`}
                        >
                          {meta.label}
                        </span>
                        {appt.source === "manual" && (
                          <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-stone-100 text-zinc-600">
                            Encaixe
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-zinc-600 mt-1">
                        {appt.service_name} ({formatPrice(appt.price_cents)})
                        {isManager && ` • ${appt.barber_name}`}
                      </p>
                      <p className="text-xs text-zinc-500 mt-0.5 tabular-nums">
                        {appt.customer_phone_display}
                      </p>
                      {appt.notes && (
                        <p className="text-xs text-amber-800 bg-amber-50 rounded-lg px-2.5 py-1 mt-1.5">
                          Obs: {appt.notes}
                        </p>
                      )}
                    </div>
                  </div>

                  <a
                    href={appt.whatsapp_url}
                    target="_blank"
                    rel="noreferrer"
                    className="w-10 h-10 rounded-xl bg-emerald-50 text-emerald-700 hover:bg-emerald-100 border border-emerald-200 flex items-center justify-center shrink-0 transition"
                    title="Abrir WhatsApp do cliente"
                  >
                    <MessageCircle className="w-5 h-5" />
                  </a>
                </div>

                {appt.status === "confirmed" && (
                  <div className="grid grid-cols-4 gap-2 pt-2.5 border-t border-stone-100 text-xs font-semibold">
                    <button
                      type="button"
                      onClick={() => handleStatusChange(appt, "completed")}
                      className="h-9 flex items-center justify-center gap-1 rounded-xl bg-blue-50 text-blue-700 hover:bg-blue-100 transition"
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>Feito</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleStatusChange(appt, "no_show")}
                      className="h-9 flex items-center justify-center gap-1 rounded-xl bg-amber-50 text-amber-800 hover:bg-amber-100 transition"
                    >
                      <UserX className="w-3.5 h-3.5" />
                      <span>Faltou</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleStatusChange(appt, "cancelled")}
                      className="h-9 flex items-center justify-center gap-1 rounded-xl bg-red-50 text-red-700 hover:bg-red-100 transition"
                    >
                      <X className="w-3.5 h-3.5" />
                      <span>Cancelar</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleBlockPhone(appt)}
                      className="h-9 flex items-center justify-center gap-1 rounded-xl bg-stone-100 text-zinc-600 hover:bg-stone-200 transition"
                      title="Bloquear este telefone"
                    >
                      <Ban className="w-3.5 h-3.5" />
                      <span>Bloq.</span>
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Modal de encaixe manual */}
      {showManualModal && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-end sm:items-center justify-center p-0 sm:p-4">
          <div className="bg-white w-full sm:max-w-md rounded-t-3xl sm:rounded-2xl p-5 space-y-4 max-h-[90vh] overflow-y-auto shadow-xl">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-base text-zinc-900">Novo Encaixe Manual</h3>
              <button
                type="button"
                onClick={() => setShowManualModal(false)}
                className="w-8 h-8 rounded-lg bg-stone-100 hover:bg-stone-200 flex items-center justify-center"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleCreateManual} className="space-y-3">
              {isManager && (
                <div>
                  <label className="block text-xs font-semibold text-zinc-600 mb-1">
                    Barbeiro
                  </label>
                  <select
                    required
                    value={manualBarberId}
                    onChange={(e) => setManualBarberId(e.target.value)}
                    className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm bg-white"
                  >
                    {activeBarbers
                      .map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.name}
                        </option>
                      ))}
                  </select>
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-zinc-600 mb-1">Serviço</label>
                <select
                  required
                  value={manualServiceId}
                  onChange={(e) => setManualServiceId(e.target.value)}
                  className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm bg-white"
                >
                  {activeServices
                    .map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name} ({s.duration_minutes} min)
                      </option>
                    ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-xs font-semibold text-zinc-600 mb-1">Data</label>
                  <input
                    type="date"
                    required
                    value={manualDate}
                    onChange={(e) => setManualDate(e.target.value)}
                    className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-zinc-600 mb-1">
                    Horário
                  </label>
                  <input
                    type="time"
                    required
                    value={manualTime}
                    onChange={(e) => setManualTime(e.target.value)}
                    className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-zinc-600 mb-1">
                  Nome do cliente
                </label>
                <input
                  type="text"
                  required
                  value={manualName}
                  onChange={(e) => setManualName(e.target.value)}
                  placeholder="Ex: Marcos"
                  className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-zinc-600 mb-1">
                  Telefone / WhatsApp
                </label>
                <input
                  type="tel"
                  required
                  inputMode="numeric"
                  value={manualPhone}
                  onChange={(e) => setManualPhone(maskBrPhone(e.target.value))}
                  placeholder="(11) 98888-7777"
                  className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm tabular-nums"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-zinc-600 mb-1">
                  Observação (opcional)
                </label>
                <input
                  type="text"
                  value={manualNotes}
                  onChange={(e) => setManualNotes(e.target.value)}
                  placeholder="Ex: Cliente ligou no WhatsApp"
                  className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm"
                />
              </div>

              {manualError && (
                <p className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">
                  {manualError}
                </p>
              )}

              <button
                type="submit"
                disabled={savingManual}
                className="w-full h-11 bg-amber-600 hover:bg-amber-500 text-white font-bold rounded-xl text-sm transition"
              >
                {savingManual ? "Salvando..." : "Salvar Encaixe"}
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
