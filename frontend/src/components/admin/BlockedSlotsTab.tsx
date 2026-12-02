import { useCallback, useEffect, useState } from "react";
import { CalendarOff, Globe, Trash2 } from "lucide-react";
import { AdminBarber, api, ApiError, AuthMe, BlockedSlot } from "../../api/client";
import { getTodayIsoInTz } from "../../utils/format";

interface BlockedSlotsTabProps {
  me: AuthMe;
  barbers: AdminBarber[];
  timezone?: string | null;
}

export function BlockedSlotsTab({ me, barbers, timezone }: BlockedSlotsTabProps) {
  const isManager = me.role === "manager";
  const today = getTodayIsoInTz(timezone);

  const [slots, setSlots] = useState<BlockedSlot[]>([]);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [conflictWarning, setConflictWarning] = useState<string | null>(null);

  const [scope, setScope] = useState<"barber" | "barbershop">("barber");
  const [barberId, setBarberId] = useState<string>(me.barber_id || barbers[0]?.id || "");
  const [mode, setMode] = useState<"time_range" | "full_day" | "date_range">("time_range");
  const [startDate, setStartDate] = useState(today);
  const [endDate, setEndDate] = useState(today);
  const [startTime, setStartTime] = useState("14:00");
  const [endTime, setEndTime] = useState("16:00");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!barberId && (me.barber_id || barbers[0]?.id)) {
      setBarberId(me.barber_id || barbers[0]?.id || "");
    }
  }, [barbers, me.barber_id, barberId]);

  const loadSlots = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.listBlockedSlots();
      setSlots(data);
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao carregar bloqueios.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSlots();
  }, [loadSlots]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setFeedback(null);
    setConflictWarning(null);
    try {
      const created = await api.createBlockedSlot({
        scope: isManager ? scope : "barber",
        barber_id: scope === "barbershop" ? null : isManager ? barberId : me.barber_id,
        mode,
        start_date: startDate,
        end_date: mode === "date_range" ? endDate : null,
        start_time: mode === "time_range" ? `${startTime}:00` : null,
        end_time: mode === "time_range" ? `${endTime}:00` : null,
        reason: reason.trim() || undefined,
      });
      setReason("");
      setFeedback("Bloqueio salvo! Horários já foram retirados da agenda pública.");
      const conflicts = created.conflicting_appointments ?? 0;
      if (conflicts > 0) {
        setConflictWarning(
          `Atenção: ${conflicts} agendamento(s) confirmado(s) neste período continuam marcados. ` +
            "Abra a Agenda, cancele-os e avise os clientes pelo WhatsApp."
        );
      }
      await loadSlots();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao criar bloqueio.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(slot: BlockedSlot) {
    if (!window.confirm(`Remover bloqueio "${slot.local_label}"?`)) return;
    try {
      await api.deleteBlockedSlot(slot.id);
      await loadSlots();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao remover bloqueio.");
    }
  }

  return (
    <div className="space-y-4">
      <form
        onSubmit={handleCreate}
        className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-stone-200 space-y-3.5"
      >
        <div className="flex items-center gap-2 font-bold text-sm sm:text-[15px] text-zinc-900">
          <CalendarOff className="w-4 h-4 text-amber-600" />
          <h2>Novo Bloqueio (Horário, Dia ou Férias)</h2>
        </div>

        {isManager && (
          <div className="space-y-2.5">
            <div className="grid grid-cols-2 gap-2 text-xs font-semibold">
              <button
                type="button"
                onClick={() => setScope("barber")}
                className={`h-10 px-3 rounded-xl border transition ${
                  scope === "barber"
                    ? "bg-zinc-900 text-white border-zinc-900"
                    : "bg-stone-50 text-zinc-700 border-stone-200"
                }`}
              >
                Por Barbeiro
              </button>
              <button
                type="button"
                onClick={() => setScope("barbershop")}
                className={`h-10 px-3 rounded-xl border flex items-center justify-center gap-1.5 transition ${
                  scope === "barbershop"
                    ? "bg-amber-600 text-white border-amber-600"
                    : "bg-stone-50 text-zinc-700 border-stone-200"
                }`}
              >
                <Globe className="w-3.5 h-3.5" />
                <span>Barbearia Inteira</span>
              </button>
            </div>

            {scope === "barber" && (
              <select
                value={barberId}
                onChange={(e) => setBarberId(e.target.value)}
                className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm bg-white"
              >
                {barbers.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            )}
          </div>
        )}

        <div className="grid grid-cols-3 gap-2 text-xs font-semibold">
          {[
            { id: "time_range", label: "Horário" },
            { id: "full_day", label: "Dia inteiro" },
            { id: "date_range", label: "Período" },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setMode(item.id as "time_range" | "full_day" | "date_range")}
              className={`h-10 rounded-xl border transition ${
                mode === item.id
                  ? "bg-amber-50 text-amber-900 border-amber-500 ring-1 ring-amber-500"
                  : "bg-stone-50 text-zinc-600 border-stone-200"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-2 gap-2.5">
          <div className={mode === "date_range" ? "" : "col-span-2"}>
            <label className="block text-xs font-semibold text-zinc-600 mb-1">
              {mode === "date_range" ? "Data inicial" : "Data"}
            </label>
            <input
              type="date"
              required
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm"
            />
          </div>

          {mode === "date_range" && (
            <div>
              <label className="block text-xs font-semibold text-zinc-600 mb-1">Data final</label>
              <input
                type="date"
                required
                min={startDate}
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm"
              />
            </div>
          )}
        </div>

        {mode === "time_range" && (
          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="block text-xs font-semibold text-zinc-600 mb-1">Início</label>
              <input
                type="time"
                required
                value={startTime}
                onChange={(e) => setStartTime(e.target.value)}
                className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-zinc-600 mb-1">Fim</label>
              <input
                type="time"
                required
                value={endTime}
                onChange={(e) => setEndTime(e.target.value)}
                className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm tabular-nums"
              />
            </div>
          </div>
        )}

        <div>
          <label className="block text-xs font-semibold text-zinc-600 mb-1">
            Motivo (opcional)
          </label>
          <input
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Ex: Feriado, Consulta médica, Férias"
            className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm"
          />
        </div>

        {conflictWarning && (
          <div className="bg-amber-50 border border-amber-300 text-amber-900 text-xs font-medium rounded-xl p-3">
            {conflictWarning}
          </div>
        )}
        {feedback && (
          <p className="text-xs bg-amber-50 border border-amber-200 text-amber-900 rounded-xl p-3">
            {feedback}
          </p>
        )}

        <button
          type="submit"
          disabled={saving}
          className="w-full h-11 bg-zinc-900 hover:bg-zinc-800 text-white font-bold rounded-xl text-sm transition"
        >
          {saving ? "Bloqueando..." : "Salvar Bloqueio"}
        </button>
      </form>

      {/* Lista de bloqueios futuros */}
      <div className="space-y-2.5">
        <h3 className="text-xs font-bold uppercase tracking-wide text-zinc-500 px-1">
          Bloqueios ativos
        </h3>

        {loading ? (
          <div className="bg-white rounded-2xl p-5 text-center text-xs text-zinc-400 border border-stone-200">
            Carregando...
          </div>
        ) : slots.length === 0 ? (
          <div className="bg-white rounded-2xl p-6 text-center text-xs text-zinc-500 border border-dashed border-stone-300">
            Nenhum bloqueio futuro cadastrado.
          </div>
        ) : (
          slots.map((slot) => {
            const canDelete = isManager || slot.barber_id === me.barber_id;
            return (
              <div
                key={slot.id}
                className="bg-white rounded-2xl p-4 shadow-sm border border-stone-200 flex items-center justify-between gap-3"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-1.5">
                    {slot.is_global ? (
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-900">
                        Barbearia inteira
                      </span>
                    ) : (
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-stone-200 text-zinc-700">
                        {slot.barber_name || "Barbeiro"}
                      </span>
                    )}
                  </div>
                  <p className="text-sm font-bold text-zinc-900 tabular-nums">
                    {slot.local_label}
                  </p>
                  {slot.reason && <p className="text-xs text-zinc-500">{slot.reason}</p>}
                </div>

                {canDelete && (
                  <button
                    type="button"
                    onClick={() => handleDelete(slot)}
                    className="w-9 h-9 rounded-xl bg-red-50 text-red-600 hover:bg-red-100 border border-red-200 flex items-center justify-center shrink-0 transition"
                    title="Remover bloqueio"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
