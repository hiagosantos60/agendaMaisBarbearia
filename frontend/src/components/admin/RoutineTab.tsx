import { useCallback, useEffect, useState } from "react";
import { Clock, Save } from "lucide-react";
import {
  AdminBarber,
  api,
  ApiError,
  AuthMe,
  WorkingHoursDay,
} from "../../api/client";
import { WEEKDAY_FULL } from "../../utils/format";

interface RoutineTabProps {
  me: AuthMe;
  barbers: AdminBarber[];
}

function normalizeTimeInput(t: string | null): string {
  if (!t) return "";
  return t.slice(0, 5);
}

export function RoutineTab({ me, barbers }: RoutineTabProps) {
  const isManager = me.role === "manager";
  const [selectedBarberId, setSelectedBarberId] = useState<string>(
    me.barber_id || barbers[0]?.id || ""
  );
  const [days, setDays] = useState<WorkingHoursDay[]>([]);
  const [applyToAll, setApplyToAll] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedBarberId && (me.barber_id || barbers[0]?.id)) {
      setSelectedBarberId(me.barber_id || barbers[0]?.id || "");
    }
  }, [barbers, me.barber_id, selectedBarberId]);

  const loadRoutine = useCallback(async () => {
    if (!selectedBarberId) return;
    setLoading(true);
    try {
      const data = await api.getWorkingHours(selectedBarberId);
      setDays(
        data.map((d) => ({
          ...d,
          open_time: normalizeTimeInput(d.open_time),
          close_time: normalizeTimeInput(d.close_time),
          break_start: d.break_start ? normalizeTimeInput(d.break_start) : null,
          break_end: d.break_end ? normalizeTimeInput(d.break_end) : null,
        }))
      );
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao carregar rotina.");
    } finally {
      setLoading(false);
    }
  }, [selectedBarberId]);

  useEffect(() => {
    loadRoutine();
  }, [loadRoutine]);

  function updateDay(weekday: number, patch: Partial<WorkingHoursDay>) {
    setDays((prev) =>
      prev.map((d) => (d.weekday === weekday ? { ...d, ...patch } : d))
    );
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedBarberId) return;
    setSaving(true);
    setFeedback(null);

    try {
      const payload = days.map((d) => ({
        weekday: d.weekday,
        is_open: d.is_open,
        open_time: `${d.open_time.slice(0, 5)}:00`,
        close_time: `${d.close_time.slice(0, 5)}:00`,
        break_start: d.break_start ? `${d.break_start.slice(0, 5)}:00` : null,
        break_end: d.break_end ? `${d.break_end.slice(0, 5)}:00` : null,
      }));
      await api.updateWorkingHours(selectedBarberId, payload, isManager && applyToAll);
      setFeedback(
        isManager && applyToAll
          ? "Rotina semanal aplicada a todos os barbeiros!"
          : "Rotina semanal salva com sucesso!"
      );
      setApplyToAll(false);
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao salvar rotina.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={handleSave} className="space-y-4">
      <div className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-stone-200 space-y-3">
        <div className="flex items-center gap-2 font-bold text-sm sm:text-[15px] text-zinc-900">
          <Clock className="w-4 h-4 text-amber-600" />
          <h2>Rotina Semanal Fixa</h2>
        </div>
        <p className="text-xs text-zinc-500 leading-relaxed">
          Defina os dias de atendimento, horário de entrada, saída e pausa de almoço.
        </p>

        {isManager && barbers.length > 0 && (
          <div>
            <label className="block text-xs font-semibold text-zinc-600 mb-1">
              Editando rotina de:
            </label>
            <select
              value={selectedBarberId}
              onChange={(e) => setSelectedBarberId(e.target.value)}
              className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm bg-white"
            >
              {barbers.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {loading ? (
        <div className="bg-white rounded-2xl p-6 text-center text-xs text-zinc-400 border border-stone-200">
          Carregando rotina...
        </div>
      ) : (
        <div className="space-y-2.5">
          {days.map((day) => (
            <div
              key={day.weekday}
              className="bg-white rounded-2xl p-4 shadow-sm border border-stone-200 space-y-3"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-sm text-zinc-900">
                  {WEEKDAY_FULL[day.weekday]}
                </span>

                <button
                  type="button"
                  role="switch"
                  aria-checked={day.is_open}
                  onClick={() => updateDay(day.weekday, { is_open: !day.is_open })}
                  className={`inline-flex items-center gap-2 h-8 px-3 rounded-full text-xs font-semibold border transition ${
                    day.is_open
                      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                      : "bg-stone-100 text-zinc-500 border-stone-200"
                  }`}
                >
                  <span
                    className={`w-2 h-2 rounded-full ${
                      day.is_open ? "bg-emerald-500" : "bg-zinc-400"
                    }`}
                  />
                  <span>{day.is_open ? "Aberto" : "Folga"}</span>
                </button>
              </div>

              {day.is_open && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-2 border-t border-stone-100">
                  <div>
                    <label className="block text-[11px] font-medium text-zinc-500 mb-1">
                      Abertura
                    </label>
                    <input
                      type="time"
                      required
                      value={day.open_time}
                      onChange={(e) => updateDay(day.weekday, { open_time: e.target.value })}
                      className="w-full h-10 rounded-xl border border-stone-300 px-2.5 text-sm tabular-nums"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-medium text-zinc-500 mb-1">
                      Fechamento
                    </label>
                    <input
                      type="time"
                      required
                      value={day.close_time}
                      onChange={(e) => updateDay(day.weekday, { close_time: e.target.value })}
                      className="w-full h-10 rounded-xl border border-stone-300 px-2.5 text-sm tabular-nums"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-medium text-zinc-500 mb-1">
                      Início almoço
                    </label>
                    <input
                      type="time"
                      value={day.break_start || ""}
                      onChange={(e) =>
                        updateDay(day.weekday, { break_start: e.target.value || null })
                      }
                      className="w-full h-10 rounded-xl border border-stone-200 px-2.5 text-sm tabular-nums bg-stone-50"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-medium text-zinc-500 mb-1">
                      Fim almoço
                    </label>
                    <input
                      type="time"
                      value={day.break_end || ""}
                      onChange={(e) =>
                        updateDay(day.weekday, { break_end: e.target.value || null })
                      }
                      className="w-full h-10 rounded-xl border border-stone-200 px-2.5 text-sm tabular-nums bg-stone-50"
                    />
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {isManager && barbers.length > 1 && (
        <label className="flex items-center gap-2.5 bg-amber-50 border border-amber-200 rounded-xl p-3.5 text-xs font-medium text-amber-950 cursor-pointer">
          <input
            type="checkbox"
            checked={applyToAll}
            onChange={(e) => setApplyToAll(e.target.checked)}
            className="w-4 h-4 accent-amber-600"
          />
          <span>Aplicar esta mesma rotina para todos os barbeiros da barbearia</span>
        </label>
      )}

      {feedback && (
        <p className="text-xs bg-emerald-50 border border-emerald-200 text-emerald-900 rounded-xl p-3">
          {feedback}
        </p>
      )}

      <button
        type="submit"
        disabled={saving || loading}
        className="w-full h-12 flex items-center justify-center gap-2 bg-zinc-900 hover:bg-zinc-800 text-white font-bold rounded-xl text-sm transition"
      >
        <Save className="w-4 h-4" />
        <span>{saving ? "Salvando..." : "Salvar Rotina Semanal"}</span>
      </button>
    </form>
  );
}
