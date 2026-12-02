import { useEffect, useState } from "react";
import { KeyRound, Pencil, Plus, Scissors, Store, Trash2, UserPlus, Users, X } from "lucide-react";
import {
  AdminBarber,
  AdminService,
  api,
  ApiError,
  BarbershopSettings,
} from "../../api/client";
import { BRAZIL_TIMEZONES, formatPrice, maskBrPhone } from "../../utils/format";

const SLOT_INTERVAL_OPTIONS = [10, 15, 20, 30, 45, 60];
const LEAD_TIME_OPTIONS: { value: number; label: string }[] = [
  { value: 0, label: "Sem antecedência" },
  { value: 15, label: "15 min" },
  { value: 30, label: "30 min" },
  { value: 60, label: "1 hora" },
  { value: 120, label: "2 horas" },
  { value: 180, label: "3 horas" },
  { value: 360, label: "6 horas" },
  { value: 720, label: "12 horas" },
];

interface ManagementTabProps {
  barbers: AdminBarber[];
  services: AdminService[];
  settings: BarbershopSettings | null;
  onRefresh: () => Promise<void>;
}

export function ManagementTab({
  barbers,
  services,
  settings,
  onRefresh,
}: ManagementTabProps) {
  const [subTab, setSubTab] = useState<"barbers" | "services" | "shop">("barbers");
  const [feedback, setFeedback] = useState<string | null>(null);

  // Novo barbeiro + login proprio
  const [barberName, setBarberName] = useState("");
  const [barberPhone, setBarberPhone] = useState("");
  const [barberEmail, setBarberEmail] = useState("");
  const [barberPassword, setBarberPassword] = useState("");
  const [savingBarber, setSavingBarber] = useState(false);

  // Novo servico
  const [serviceName, setServiceName] = useState("");
  const [serviceDuration, setServiceDuration] = useState("30");
  const [servicePrice, setServicePrice] = useState("45");
  const [savingService, setSavingService] = useState(false);

  // Edicao inline de servico
  const [editingServiceId, setEditingServiceId] = useState<string | null>(null);
  const [editServiceName, setEditServiceName] = useState("");
  const [editServiceDuration, setEditServiceDuration] = useState("30");
  const [editServicePrice, setEditServicePrice] = useState("0");
  const [savingEditService, setSavingEditService] = useState(false);

  // Dados da barbearia
  const [shopName, setShopName] = useState(settings?.name || "");
  const [shopWhatsapp, setShopWhatsapp] = useState(settings?.whatsapp_phone || "");
  const [shopAddress, setShopAddress] = useState(settings?.address || "");
  const [horizonDays, setHorizonDays] = useState(String(settings?.booking_horizon_days || 14));
  const [slotInterval, setSlotInterval] = useState(String(settings?.slot_interval_minutes || 30));
  const [leadTime, setLeadTime] = useState(String(settings?.min_lead_time_minutes ?? 30));
  const [shopTimezone, setShopTimezone] = useState(settings?.timezone || "America/Sao_Paulo");
  const [maxPerPhone, setMaxPerPhone] = useState(
    String(settings?.max_active_bookings_per_phone || 2)
  );
  const [notifyManager, setNotifyManager] = useState(
    settings?.notify_manager_on_all_bookings ?? true
  );
  const [savingShop, setSavingShop] = useState(false);

  useEffect(() => {
    if (!settings) return;
    setShopName(settings.name);
    setShopWhatsapp(settings.whatsapp_phone);
    setShopAddress(settings.address || "");
    setHorizonDays(String(settings.booking_horizon_days));
    setSlotInterval(String(settings.slot_interval_minutes));
    setLeadTime(String(settings.min_lead_time_minutes));
    setShopTimezone(settings.timezone);
    setMaxPerPhone(String(settings.max_active_bookings_per_phone));
    setNotifyManager(settings.notify_manager_on_all_bookings);
  }, [settings]);

  async function handleCreateBarber(e: React.FormEvent) {
    e.preventDefault();
    setSavingBarber(true);
    setFeedback(null);
    try {
      await api.createBarber({
        name: barberName.trim(),
        phone: barberPhone || undefined,
        email: barberEmail.trim(),
        password: barberPassword,
      });
      setBarberName("");
      setBarberPhone("");
      setBarberEmail("");
      setBarberPassword("");
      setFeedback("Barbeiro e login próprio criados com sucesso!");
      await onRefresh();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao cadastrar barbeiro.");
    } finally {
      setSavingBarber(false);
    }
  }

  async function handleToggleBarber(barber: AdminBarber) {
    try {
      await api.updateBarber(barber.id, { is_active: !barber.is_active });
      await onRefresh();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao atualizar barbeiro.");
    }
  }

  async function handleCreateService(e: React.FormEvent) {
    e.preventDefault();
    setSavingService(true);
    setFeedback(null);
    try {
      const priceCents = Math.round(Number(servicePrice.replace(",", ".")) * 100);
      await api.createService({
        name: serviceName.trim(),
        duration_minutes: Number(serviceDuration),
        price_cents: Number.isNaN(priceCents) ? 0 : priceCents,
      });
      setServiceName("");
      setFeedback("Serviço adicionado!");
      await onRefresh();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao criar serviço.");
    } finally {
      setSavingService(false);
    }
  }

  async function handleToggleService(service: AdminService) {
    try {
      await api.updateService(service.id, { is_active: !service.is_active });
      await onRefresh();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao atualizar serviço.");
    }
  }

  function startEditService(service: AdminService) {
    setEditingServiceId(service.id);
    setEditServiceName(service.name);
    setEditServiceDuration(String(service.duration_minutes));
    setEditServicePrice((service.price_cents / 100).toFixed(2).replace(".", ","));
    setFeedback(null);
  }

  async function handleSaveEditService(e: React.FormEvent, serviceId: string) {
    e.preventDefault();
    setSavingEditService(true);
    setFeedback(null);
    try {
      const priceCents = Math.round(Number(editServicePrice.replace(",", ".")) * 100);
      await api.updateService(serviceId, {
        name: editServiceName.trim(),
        duration_minutes: Number(editServiceDuration),
        price_cents: Number.isNaN(priceCents) ? 0 : priceCents,
      });
      setEditingServiceId(null);
      setFeedback("Serviço atualizado com sucesso!");
      await onRefresh();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao editar serviço.");
    } finally {
      setSavingEditService(false);
    }
  }

  async function handleDeleteService(service: AdminService) {
    if (
      !window.confirm(
        `Remover o serviço "${service.name}"? Agendamentos já realizados manterão o histórico.`
      )
    ) {
      return;
    }
    setFeedback(null);
    try {
      await api.deleteService(service.id);
      if (editingServiceId === service.id) setEditingServiceId(null);
      setFeedback(`Serviço "${service.name}" removido.`);
      await onRefresh();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao remover serviço.");
    }
  }

  async function handleResetBarberPassword(barber: AdminBarber) {
    const newPassword = window.prompt(
      `Nova senha para ${barber.name} (mínimo 8 caracteres). Passe a senha para ele pessoalmente.`
    );
    if (newPassword === null) return;
    if (newPassword.trim().length < 8) {
      setFeedback("A nova senha precisa ter pelo menos 8 caracteres.");
      return;
    }
    setFeedback(null);
    try {
      await api.updateBarber(barber.id, { new_password: newPassword.trim() });
      setFeedback(`Senha de ${barber.name} redefinida.`);
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao redefinir senha.");
    }
  }

  async function handleSaveShop(e: React.FormEvent) {
    e.preventDefault();
    setSavingShop(true);
    setFeedback(null);
    try {
      await api.updateSettings({
        name: shopName.trim(),
        whatsapp_phone: shopWhatsapp,
        address: shopAddress.trim(),
        booking_horizon_days: Number(horizonDays),
        slot_interval_minutes: Number(slotInterval),
        min_lead_time_minutes: Number(leadTime),
        timezone: shopTimezone,
        max_active_bookings_per_phone: Number(maxPerPhone),
        notify_manager_on_all_bookings: notifyManager,
      });
      setFeedback("Configurações da barbearia salvas!");
      await onRefresh();
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "Erro ao salvar configurações.");
    } finally {
      setSavingShop(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-3 gap-1 bg-stone-200/80 p-1 rounded-xl text-xs font-semibold">
        <button
          type="button"
          onClick={() => setSubTab("barbers")}
          className={`h-9 flex items-center justify-center gap-1.5 rounded-lg transition ${
            subTab === "barbers" ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-600"
          }`}
        >
          <Users className="w-3.5 h-3.5" />
          <span>Barbeiros</span>
        </button>
        <button
          type="button"
          onClick={() => setSubTab("services")}
          className={`h-9 flex items-center justify-center gap-1.5 rounded-lg transition ${
            subTab === "services" ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-600"
          }`}
        >
          <Scissors className="w-3.5 h-3.5" />
          <span>Serviços</span>
        </button>
        <button
          type="button"
          onClick={() => setSubTab("shop")}
          className={`h-9 flex items-center justify-center gap-1.5 rounded-lg transition ${
            subTab === "shop" ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-600"
          }`}
        >
          <Store className="w-3.5 h-3.5" />
          <span>Barbearia</span>
        </button>
      </div>

      {feedback && (
        <p className="text-xs bg-amber-50 border border-amber-200 text-amber-900 rounded-xl p-3">
          {feedback}
        </p>
      )}

      {subTab === "barbers" && (
        <div className="space-y-4">
          <form
            onSubmit={handleCreateBarber}
            className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-stone-200 space-y-3"
          >
            <div className="flex items-center gap-2 font-bold text-sm">
              <UserPlus className="w-4 h-4 text-amber-600" />
              <h3>Adicionar Barbeiro (com login próprio)</h3>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <input
                type="text"
                required
                placeholder="Nome do barbeiro"
                value={barberName}
                onChange={(e) => setBarberName(e.target.value)}
                className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm"
              />
              <input
                type="tel"
                placeholder="WhatsApp (opcional)"
                value={barberPhone}
                onChange={(e) => setBarberPhone(maskBrPhone(e.target.value))}
                className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm tabular-nums"
              />
              <input
                type="email"
                required
                placeholder="E-mail de acesso"
                value={barberEmail}
                onChange={(e) => setBarberEmail(e.target.value)}
                className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm"
              />
              <input
                type="password"
                required
                minLength={6}
                placeholder="Senha inicial (mín. 6)"
                value={barberPassword}
                onChange={(e) => setBarberPassword(e.target.value)}
                className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm"
              />
            </div>
            <button
              type="submit"
              disabled={savingBarber}
              className="w-full h-11 bg-zinc-900 hover:bg-zinc-800 text-white font-bold rounded-xl text-sm transition"
            >
              {savingBarber ? "Cadastrando..." : "Cadastrar Barbeiro"}
            </button>
          </form>

          <div className="space-y-2.5">
            {barbers.map((b) => (
              <div
                key={b.id}
                className="bg-white rounded-2xl p-4 shadow-sm border border-stone-200 flex items-center justify-between gap-3"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-bold text-sm text-zinc-900">{b.name}</span>
                    {b.role === "manager" && (
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-900">
                        Gerente
                      </span>
                    )}
                    {b.telegram_connected && (
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-sky-100 text-sky-800">
                        Telegram OK
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-zinc-500 mt-0.5 truncate">
                    {b.email || "Sem login vinculado"}
                  </p>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                {b.user_id && (
                  <button
                    type="button"
                    onClick={() => handleResetBarberPassword(b)}
                    title="Redefinir senha"
                    aria-label={`Redefinir senha de ${b.name}`}
                    className="w-9 h-9 flex items-center justify-center rounded-xl border border-stone-200 bg-stone-50 text-zinc-600 hover:text-zinc-900"
                  >
                    <KeyRound className="w-4 h-4" />
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => handleToggleBarber(b)}
                  className={`h-9 text-xs font-semibold px-3.5 rounded-xl border shrink-0 transition ${
                    b.is_active
                      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                      : "bg-stone-100 text-zinc-500 border-stone-200"
                  }`}
                >
                  {b.is_active ? "Ativo" : "Inativo"}
                </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {subTab === "services" && (
        <div className="space-y-4">
          <form
            onSubmit={handleCreateService}
            className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-stone-200 space-y-3"
          >
            <div className="flex items-center gap-2 font-bold text-sm">
              <Plus className="w-4 h-4 text-amber-600" />
              <h3>Novo Serviço</h3>
            </div>
            <input
              type="text"
              required
              placeholder="Nome (ex: Corte Degradê)"
              value={serviceName}
              onChange={(e) => setServiceName(e.target.value)}
              className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm"
            />
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-xs font-semibold text-zinc-600 mb-1">
                  Duração (min)
                </label>
                <input
                  type="number"
                  required
                  min={10}
                  max={240}
                  step={5}
                  value={serviceDuration}
                  onChange={(e) => setServiceDuration(e.target.value)}
                  className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm tabular-nums"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-zinc-600 mb-1">
                  Preço (R$)
                </label>
                <input
                  type="text"
                  required
                  inputMode="decimal"
                  value={servicePrice}
                  onChange={(e) => setServicePrice(e.target.value)}
                  className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm tabular-nums"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={savingService}
              className="w-full h-11 bg-zinc-900 hover:bg-zinc-800 text-white font-bold rounded-xl text-sm transition"
            >
              {savingService ? "Adicionando..." : "Adicionar Serviço"}
            </button>
          </form>

          <div className="space-y-2.5">
            {services.map((s) => {
              const isEditing = editingServiceId === s.id;
              return (
                <div
                  key={s.id}
                  className="bg-white rounded-2xl p-4 shadow-sm border border-stone-200 space-y-3"
                >
                  {isEditing ? (
                    <form
                      onSubmit={(e) => handleSaveEditService(e, s.id)}
                      className="space-y-3"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-amber-700">Editando serviço</span>
                        <button
                          type="button"
                          onClick={() => setEditingServiceId(null)}
                          className="w-7 h-7 rounded-lg bg-stone-100 flex items-center justify-center text-zinc-500 hover:text-zinc-800"
                        >
                          <X className="w-4 h-4" />
                        </button>
                      </div>
                      <input
                        type="text"
                        required
                        value={editServiceName}
                        onChange={(e) => setEditServiceName(e.target.value)}
                        className="w-full h-10 rounded-xl border border-stone-300 px-3 text-sm"
                      />
                      <div className="grid grid-cols-2 gap-2.5">
                        <div>
                          <label className="block text-[11px] font-medium text-zinc-500 mb-1">
                            Duração (min)
                          </label>
                          <input
                            type="number"
                            required
                            min={10}
                            max={240}
                            step={5}
                            value={editServiceDuration}
                            onChange={(e) => setEditServiceDuration(e.target.value)}
                            className="w-full h-10 rounded-xl border border-stone-300 px-3 text-sm tabular-nums"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] font-medium text-zinc-500 mb-1">
                            Preço (R$)
                          </label>
                          <input
                            type="text"
                            required
                            inputMode="decimal"
                            value={editServicePrice}
                            onChange={(e) => setEditServicePrice(e.target.value)}
                            className="w-full h-10 rounded-xl border border-stone-300 px-3 text-sm tabular-nums"
                          />
                        </div>
                      </div>
                      <div className="grid grid-cols-2 gap-2">
                        <button
                          type="button"
                          onClick={() => setEditingServiceId(null)}
                          className="h-10 rounded-xl bg-stone-100 text-zinc-700 font-semibold text-xs"
                        >
                          Cancelar
                        </button>
                        <button
                          type="submit"
                          disabled={savingEditService}
                          className="h-10 rounded-xl bg-amber-600 text-white font-bold text-xs"
                        >
                          {savingEditService ? "Salvando..." : "Salvar"}
                        </button>
                      </div>
                    </form>
                  ) : (
                    <div className="flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <p className="font-bold text-sm text-zinc-900 truncate">{s.name}</p>
                        <p className="text-xs text-zinc-500 mt-0.5 tabular-nums">
                          {s.duration_minutes} min • {formatPrice(s.price_cents)}
                        </p>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          onClick={() => handleToggleService(s)}
                          className={`h-9 text-xs font-semibold px-3 rounded-xl border transition ${
                            s.is_active
                              ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                              : "bg-stone-100 text-zinc-500 border-stone-200"
                          }`}
                        >
                          {s.is_active ? "Ativo" : "Pausado"}
                        </button>
                        <button
                          type="button"
                          onClick={() => startEditService(s)}
                          className="w-9 h-9 rounded-xl bg-amber-50 text-amber-700 hover:bg-amber-100 border border-amber-200 flex items-center justify-center transition"
                          title="Editar serviço e preço"
                        >
                          <Pencil className="w-4 h-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteService(s)}
                          className="w-9 h-9 rounded-xl bg-red-50 text-red-600 hover:bg-red-100 border border-red-200 flex items-center justify-center transition"
                          title="Remover serviço"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {subTab === "shop" && settings && (
        <form
          onSubmit={handleSaveShop}
          className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-stone-200 space-y-3.5"
        >
          <h3 className="font-bold text-sm sm:text-[15px]">Dados e Regras da Barbearia</h3>
          <div>
            <label className="block text-xs font-semibold text-zinc-600 mb-1">
              Nome da barbearia
            </label>
            <input
              type="text"
              required
              value={shopName}
              onChange={(e) => setShopName(e.target.value)}
              className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-zinc-600 mb-1">
              WhatsApp da barbearia (para clientes remarcarem)
            </label>
            <input
              type="tel"
              required
              value={shopWhatsapp}
              onChange={(e) => setShopWhatsapp(e.target.value)}
              className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm tabular-nums"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-zinc-600 mb-1">Endereço</label>
            <input
              type="text"
              value={shopAddress}
              onChange={(e) => setShopAddress(e.target.value)}
              className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm"
            />
          </div>
          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="block text-xs font-semibold text-zinc-600 mb-1">
                Dias à frente (até 90)
              </label>
              <input
                type="number"
                min={1}
                max={90}
                value={horizonDays}
                onChange={(e) => setHorizonDays(e.target.value)}
                className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-zinc-600 mb-1">
                Máx. ativos / tel.
              </label>
              <input
                type="number"
                min={1}
                max={10}
                value={maxPerPhone}
                onChange={(e) => setMaxPerPhone(e.target.value)}
                className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm tabular-nums"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="block text-xs font-semibold text-zinc-600 mb-1">
                Intervalo entre horários
              </label>
              <select
                value={slotInterval}
                onChange={(e) => setSlotInterval(e.target.value)}
                className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm bg-white"
              >
                {SLOT_INTERVAL_OPTIONS.map((m) => (
                  <option key={m} value={m}>
                    {m} min
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-zinc-600 mb-1">
                Antecedência mínima
              </label>
              <select
                value={leadTime}
                onChange={(e) => setLeadTime(e.target.value)}
                className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm bg-white"
              >
                {LEAD_TIME_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-zinc-600 mb-1">Fuso horário</label>
            <select
              value={shopTimezone}
              onChange={(e) => setShopTimezone(e.target.value)}
              className="w-full h-11 rounded-xl border border-stone-300 px-3 text-sm bg-white"
            >
              {!BRAZIL_TIMEZONES.some((tz) => tz.value === shopTimezone) && (
                <option value={shopTimezone}>{shopTimezone}</option>
              )}
              {BRAZIL_TIMEZONES.map((tz) => (
                <option key={tz.value} value={tz.value}>
                  {tz.label}
                </option>
              ))}
            </select>
          </div>
          <label className="flex items-center gap-2.5 text-xs text-zinc-700 pt-1 cursor-pointer">
            <input
              type="checkbox"
              checked={notifyManager}
              onChange={(e) => setNotifyManager(e.target.checked)}
              className="w-4 h-4 accent-amber-600"
            />
            <span>Enviar cópia de todos os agendamentos para o Telegram da barbearia</span>
          </label>
          <button
            type="submit"
            disabled={savingShop}
            className="w-full h-11 bg-zinc-900 hover:bg-zinc-800 text-white font-bold rounded-xl text-sm transition"
          >
            {savingShop ? "Salvando..." : "Salvar Configurações"}
          </button>
        </form>
      )}
    </div>
  );
}
