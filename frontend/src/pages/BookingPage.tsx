import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  AlertCircle,
  Calendar,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  Lock,
  MapPin,
  Scissors,
} from "lucide-react";
import {
  api,
  ApiError,
  DaySummary,
  PublicBarbershop,
  TimeSlot,
} from "../api/client";
import { TurnstileWidget, TurnstileWidgetHandle } from "../components/TurnstileWidget";
import {
  formatIsoDateShort,
  formatPrice,
  formatYearMonthLabel,
  getInitials,
  maskBrPhone,
  rememberSlug,
  STORAGE_KEYS,
  WEEKDAY_SHORT,
} from "../utils/format";

function StepHeader({
  step,
  title,
  right,
}: {
  step: number;
  title: string;
  right?: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-2">
      <div className="flex items-center gap-2.5 min-w-0">
        <span className="w-6 h-6 rounded-full bg-amber-100 text-amber-800 text-xs font-bold flex items-center justify-center shrink-0">
          {step}
        </span>
        <h2 className="text-sm sm:text-[15px] font-bold text-zinc-900 truncate">{title}</h2>
      </div>
      {right}
    </div>
  );
}

export function BookingPage() {
  const { slug = "" } = useParams();
  const navigate = useNavigate();

  const [shop, setShop] = useState<PublicBarbershop | null>(null);
  const [loadingShop, setLoadingShop] = useState(true);
  const [shopError, setShopError] = useState<string | null>(null);

  const [selectedBarberId, setSelectedBarberId] = useState<string>("");
  const [selectedServiceId, setSelectedServiceId] = useState<string>("");
  const [days, setDays] = useState<DaySummary[]>([]);
  const [loadingDays, setLoadingDays] = useState(false);

  const [selectedDate, setSelectedDate] = useState<string>("");
  const [selectedMonth, setSelectedMonth] = useState<string>("");
  const [slots, setSlots] = useState<TimeSlot[]>([]);
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [selectedSlot, setSelectedSlot] = useState<TimeSlot | null>(null);

  const [customerName, setCustomerName] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [website, setWebsite] = useState(""); // Honeypot invisivel
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const dateStripRef = useRef<HTMLDivElement | null>(null);
  const turnstileRef = useRef<TurnstileWidgetHandle | null>(null);

  function scrollDateStrip(direction: "left" | "right") {
    if (!dateStripRef.current) return;
    const offset = direction === "left" ? -260 : 260;
    dateStripRef.current.scrollBy({ left: offset, behavior: "smooth" });
  }

  function handleDateStripWheel(e: React.WheelEvent<HTMLDivElement>) {
    if (!dateStripRef.current) return;
    if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
      e.preventDefault();
      dateStripRef.current.scrollBy({ left: e.deltaY, behavior: "auto" });
    }
  }

  function selectDateAndScroll(dateStr: string) {
    setSelectedDate(dateStr);
    const ym = dateStr.slice(0, 7);
    if (ym && ym !== selectedMonth) {
      setSelectedMonth(ym);
    }
    requestAnimationFrame(() => {
      const el = dateStripRef.current?.querySelector<HTMLButtonElement>(
        `button[data-date="${dateStr}"]`
      );
      el?.scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" });
    });
  }

  function handleSelectMonth(ym: string) {
    setSelectedMonth(ym);
    const monthDays = days.filter((d) => d.date.startsWith(ym));
    const firstOpen = monthDays.find((d) => d.available_count > 0) ?? monthDays[0];
    if (firstOpen) {
      setSelectedDate(firstOpen.date);
    }
    if (dateStripRef.current) {
      dateStripRef.current.scrollTo({ left: 0, behavior: "smooth" });
    }
  }

  const loadShop = useCallback(async () => {
    setLoadingShop(true);
    setShopError(null);
    try {
      const data = await api.getBarbershop(slug);
      setShop(data);
      rememberSlug(STORAGE_KEYS.lastPublicSlug, data.slug);
      if (data.barbers.length === 1) {
        setSelectedBarberId(data.barbers[0].id);
      } else if (data.barbers.length > 0) {
        setSelectedBarberId((prev) =>
          data.barbers.some((b) => b.id === prev) ? prev : data.barbers[0].id
        );
      }
      if (data.services.length > 0) {
        setSelectedServiceId((prev) =>
          data.services.some((s) => s.id === prev) ? prev : data.services[0].id
        );
      }
    } catch (err) {
      setShopError(
        err instanceof ApiError ? err.message : "Não foi possível carregar a barbearia."
      );
    } finally {
      setLoadingShop(false);
    }
  }, [slug]);

  useEffect(() => {
    loadShop();
  }, [loadShop]);

  useEffect(() => {
    if (!slug || !selectedBarberId || !selectedServiceId) return;
    let cancelled = false;
    setLoadingDays(true);
    setSelectedSlot(null);

    api
      .getAvailableDays(slug, selectedBarberId, selectedServiceId)
      .then((result) => {
        if (cancelled) return;
        setDays(result);
        const firstAvailable = result.find((d) => d.available_count > 0);
        const initialDate = firstAvailable ? firstAvailable.date : result[0]?.date ?? "";
        setSelectedDate(initialDate);
        setSelectedMonth(initialDate ? initialDate.slice(0, 7) : "");
      })
      .catch(() => {
        if (!cancelled) setDays([]);
      })
      .finally(() => {
        if (!cancelled) setLoadingDays(false);
      });

    return () => {
      cancelled = true;
    };
  }, [slug, selectedBarberId, selectedServiceId]);

  useEffect(() => {
    if (!slug || !selectedBarberId || !selectedServiceId || !selectedDate) {
      setSlots([]);
      return;
    }
    let cancelled = false;
    setLoadingSlots(true);
    setSelectedSlot(null);

    api
      .getAvailability(slug, selectedBarberId, selectedServiceId, selectedDate)
      .then((result) => {
        if (!cancelled) setSlots(result);
      })
      .catch(() => {
        if (!cancelled) setSlots([]);
      })
      .finally(() => {
        if (!cancelled) setLoadingSlots(false);
      });

    return () => {
      cancelled = true;
    };
  }, [slug, selectedBarberId, selectedServiceId, selectedDate]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!shop || !selectedBarberId || !selectedServiceId || !selectedSlot) return;

    setSubmitError(null);
    setSubmitting(true);

    try {
      const booking = await api.createPublicAppointment(shop.slug, {
        barber_id: selectedBarberId,
        service_id: selectedServiceId,
        starts_at: selectedSlot.starts_at,
        customer_name: customerName.trim(),
        customer_phone: customerPhone,
        form_token: shop.form_token,
        website,
        turnstile_token: turnstileToken,
      });
      navigate(`/${shop.slug}/confirmacao/${booking.public_token}`, {
        state: { booking },
      });
    } catch (err) {
      const message =
        err instanceof ApiError ? err.message : "Erro ao confirmar agendamento. Tente novamente.";
      setSubmitError(message);
      // O token do Turnstile e de uso unico: gera um novo desafio para a proxima tentativa
      turnstileRef.current?.reset();
      if (err instanceof ApiError && err.status === 409) {
        try {
          const updatedSlots = await api.getAvailability(
            shop.slug,
            selectedBarberId,
            selectedServiceId,
            selectedDate
          );
          setSlots(updatedSlots);
        } catch {
          // mantem a lista atual; o cliente pode trocar de dia para recarregar
        }
        setSelectedSlot(null);
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (loadingShop) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-stone-100">
        <div className="animate-pulse text-zinc-500 text-sm font-medium">Carregando agenda...</div>
      </div>
    );
  }

  if (shopError || !shop) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-stone-100 px-4">
        <div className="bg-white rounded-2xl shadow-sm border border-stone-200 p-6 max-w-sm w-full text-center space-y-3">
          <AlertCircle className="w-10 h-10 text-red-500 mx-auto" />
          <h1 className="font-bold text-lg text-zinc-900">Barbearia indisponível</h1>
          <p className="text-sm text-zinc-600">{shopError || "Verifique o link informado."}</p>
        </div>
      </div>
    );
  }

  const showBarberStep = shop.barbers.length > 1;
  const selectedBarber = shop.barbers.find((b) => b.id === selectedBarberId);
  const selectedService = shop.services.find((s) => s.id === selectedServiceId);

  const allMonths = Array.from(new Set(days.map((d) => d.date.slice(0, 7))));
  const monthsWithSlots = allMonths.filter((ym) =>
    days.some((d) => d.date.startsWith(ym) && d.available_count > 0)
  );
  const visibleMonths = monthsWithSlots.length > 0 ? monthsWithSlots : allMonths;
  const activeMonth =
    selectedMonth && visibleMonths.includes(selectedMonth)
      ? selectedMonth
      : visibleMonths[0] ?? "";
  const visibleDays =
    visibleMonths.length > 1 && activeMonth
      ? days.filter((d) => d.date.startsWith(activeMonth))
      : days;

  let stepNum = 0;
  const barberStep = showBarberStep ? ++stepNum : 0;
  const serviceStep = ++stepNum;
  const dateStep = ++stepNum;
  const customerStep = ++stepNum;

  return (
    <div className="min-h-screen bg-stone-100 pb-14">
      {/* Barra superior limpa e alinhada a mesma coluna do conteudo */}
      <header className="bg-zinc-950 text-stone-50 border-b border-zinc-800 sticky top-0 z-30">
        <div className="max-w-xl mx-auto px-4 sm:px-6 py-4 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-amber-600 flex items-center justify-center shrink-0 shadow-sm">
              <Scissors className="w-5 h-5 text-white" />
            </div>
            <div className="min-w-0">
              <h1 className="text-base sm:text-lg font-bold leading-tight truncate">
                {shop.name}
              </h1>
              {shop.address && (
                <p className="text-xs text-zinc-400 flex items-center gap-1 mt-0.5 truncate">
                  <MapPin className="w-3.5 h-3.5 shrink-0 text-amber-400" />
                  <span className="truncate">{shop.address}</span>
                </p>
              )}
            </div>
          </div>

          <Link
            to={`/${shop.slug}/admin/login`}
            className="text-xs font-medium text-zinc-300 hover:text-white flex items-center gap-1.5 px-3 h-9 rounded-xl bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 shrink-0 transition"
            title="Área da equipe"
          >
            <Lock className="w-3.5 h-3.5 text-amber-400" />
            <span>Equipe</span>
          </Link>
        </div>
      </header>

      <main className="max-w-xl mx-auto px-4 sm:px-6 pt-5 space-y-4">
        {shop.barbers.length === 0 || shop.services.length === 0 ? (
          <div className="bg-white rounded-2xl p-6 text-center text-sm text-zinc-600 shadow-sm border border-stone-200">
            Esta barbearia ainda está configurando seus horários e serviços.
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            {/* Barbeiro */}
            {showBarberStep && (
              <section className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-stone-200/80 space-y-3.5">
                <StepHeader step={barberStep} title="Escolha o barbeiro" />
                <div className="grid grid-cols-2 gap-2.5">
                  {shop.barbers.map((barber) => {
                    const active = barber.id === selectedBarberId;
                    return (
                      <button
                        key={barber.id}
                        type="button"
                        onClick={() => setSelectedBarberId(barber.id)}
                        className={`flex items-center gap-2.5 p-3 rounded-xl border text-left transition min-h-[56px] ${
                          active
                            ? "border-amber-600 bg-amber-50/80 text-zinc-950 ring-1 ring-amber-600"
                            : "border-stone-200 bg-stone-50/70 text-zinc-700 hover:border-stone-300 hover:bg-stone-50"
                        }`}
                      >
                        <span
                          className={`w-9 h-9 rounded-full flex items-center justify-center text-xs font-bold shrink-0 ${
                            active ? "bg-amber-600 text-white" : "bg-zinc-200 text-zinc-700"
                          }`}
                        >
                          {getInitials(barber.name)}
                        </span>
                        <span className="font-semibold text-sm leading-snug line-clamp-2">
                          {barber.name}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </section>
            )}

            {/* Servico */}
            <section className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-stone-200/80 space-y-3.5">
              <StepHeader step={serviceStep} title="Escolha o serviço" />
              <div className="space-y-2">
                {shop.services.map((service) => {
                  const active = service.id === selectedServiceId;
                  return (
                    <button
                      key={service.id}
                      type="button"
                      onClick={() => setSelectedServiceId(service.id)}
                      className={`w-full flex items-center justify-between gap-3 px-4 py-3.5 rounded-xl border text-left transition ${
                        active
                          ? "border-amber-600 bg-amber-50/80 ring-1 ring-amber-600"
                          : "border-stone-200 bg-stone-50/70 hover:border-stone-300 hover:bg-stone-50"
                      }`}
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <span
                          className={`w-5 h-5 rounded-full border flex items-center justify-center shrink-0 transition ${
                            active
                              ? "border-amber-600 bg-amber-600 text-white"
                              : "border-stone-300 bg-white"
                          }`}
                        >
                          {active && <Check className="w-3 h-3 stroke-[3]" />}
                        </span>
                        <div className="min-w-0">
                          <p className="font-semibold text-sm text-zinc-900 truncate">
                            {service.name}
                          </p>
                          <p className="text-xs text-zinc-500 mt-0.5">
                            {service.duration_minutes} min
                          </p>
                        </div>
                      </div>
                      <span className="font-bold text-sm text-zinc-900 tabular-nums shrink-0">
                        {formatPrice(service.price_cents)}
                      </span>
                    </button>
                  );
                })}
              </div>
            </section>

            {/* Data e Horario */}
            <section className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-stone-200/80 space-y-4">
              <StepHeader
                step={dateStep}
                title="Dia e horário"
                right={
                  days.length > 0 && (
                    <div className="flex items-center gap-1.5 shrink-0">
                      <input
                        type="date"
                        aria-label="Ir para uma data específica"
                        min={days[0].date}
                        max={days[days.length - 1].date}
                        value={selectedDate}
                        onChange={(e) => {
                          if (e.target.value) selectDateAndScroll(e.target.value);
                        }}
                        className="h-8 text-xs font-medium text-zinc-700 bg-stone-50 border border-stone-200 rounded-lg px-2 focus:outline-none focus:ring-2 focus:ring-amber-500"
                      />
                      <button
                        type="button"
                        onClick={() => scrollDateStrip("left")}
                        aria-label="Ver dias anteriores"
                        className="w-8 h-8 rounded-lg bg-stone-100 hover:bg-stone-200 border border-stone-200 flex items-center justify-center text-zinc-700 transition"
                      >
                        <ChevronLeft className="w-4 h-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => scrollDateStrip("right")}
                        aria-label="Ver próximos dias"
                        className="w-8 h-8 rounded-lg bg-stone-100 hover:bg-stone-200 border border-stone-200 flex items-center justify-center text-zinc-700 transition"
                      >
                        <ChevronRight className="w-4 h-4" />
                      </button>
                    </div>
                  )
                }
              />

              {/* Abas de mes (quando o horizonte cobre mais de 1 mes, ex: Dez / Jan / Fev) */}
              {!loadingDays && visibleMonths.length > 1 && (
                <div className="flex gap-1.5 overflow-x-auto no-scrollbar">
                  {visibleMonths.map((ym) => {
                    const isCurrent = ym === activeMonth;
                    return (
                      <button
                        key={ym}
                        type="button"
                        onClick={() => handleSelectMonth(ym)}
                        className={`h-8 px-3.5 rounded-full text-xs font-semibold border transition shrink-0 ${
                          isCurrent
                            ? "bg-zinc-900 text-white border-zinc-900"
                            : "bg-stone-50 text-zinc-700 border-stone-200 hover:border-amber-500"
                        }`}
                      >
                        {formatYearMonthLabel(ym)}
                      </button>
                    );
                  })}
                </div>
              )}

              {/* Faixa de datas ocupando 100% da largura interna */}
              {loadingDays ? (
                <div className="text-xs text-zinc-400 py-3">Carregando dias disponíveis...</div>
              ) : (
                <div
                  ref={dateStripRef}
                  onWheel={handleDateStripWheel}
                  className="flex gap-2 overflow-x-auto no-scrollbar pb-1 snap-x snap-mandatory scroll-smooth"
                >
                  {visibleDays.map((d) => {
                    const active = d.date === selectedDate;
                    const disabled = d.available_count === 0;
                    const isToday = days[0]?.date === d.date;
                    const isTomorrow = days[1]?.date === d.date;
                    const labelTop = isToday
                      ? "Hoje"
                      : isTomorrow
                        ? "Amanhã"
                        : WEEKDAY_SHORT[d.weekday];
                    return (
                      <button
                        key={d.date}
                        data-date={d.date}
                        type="button"
                        disabled={disabled}
                        onClick={() => selectDateAndScroll(d.date)}
                        className={`snap-start flex flex-col items-center justify-center w-[74px] h-[74px] rounded-xl border transition shrink-0 ${
                          active
                            ? "bg-zinc-900 text-white border-zinc-900 shadow-sm"
                            : disabled
                              ? "bg-stone-100/80 text-zinc-400 border-stone-200/70 opacity-65 cursor-not-allowed"
                              : "bg-stone-50 text-zinc-800 border-stone-200 hover:border-amber-500 hover:bg-amber-50/40"
                        }`}
                      >
                        <span className="text-[11px] font-medium leading-none opacity-80">
                          {labelTop}
                        </span>
                        <span className="text-sm font-bold mt-1.5 tabular-nums leading-none">
                          {formatIsoDateShort(d.date)}
                        </span>
                        <span
                          className={`text-[10px] mt-1.5 leading-none ${
                            active
                              ? "text-amber-300 font-semibold"
                              : disabled
                                ? "text-zinc-400"
                                : "text-emerald-700 font-semibold"
                          }`}
                        >
                          {disabled
                            ? d.is_open
                              ? "Lotado"
                              : "Fechado"
                            : `${d.available_count} liv.`}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}

              {/* Grade de horarios */}
              <div className="pt-1 border-t border-stone-100">
                <div className="flex items-center justify-between text-xs text-zinc-500 mb-2.5">
                  <span className="flex items-center gap-1.5 font-medium">
                    <Clock className="w-3.5 h-3.5 text-amber-600" />
                    Horários disponíveis
                  </span>
                  {selectedDate && (
                    <span className="font-medium text-zinc-600 tabular-nums">
                      {formatIsoDateShort(selectedDate)}
                    </span>
                  )}
                </div>

                {loadingSlots ? (
                  <div className="text-xs text-zinc-400 py-4 text-center">
                    Buscando horários...
                  </div>
                ) : slots.length === 0 ? (
                  <div className="text-xs sm:text-sm text-zinc-500 bg-stone-50 rounded-xl p-4 text-center border border-dashed border-stone-200">
                    Nenhum horário disponível nesta data. Selecione outro dia acima.
                  </div>
                ) : (
                  <div className="grid grid-cols-3 sm:grid-cols-4 md:grid-cols-5 gap-2">
                    {slots.map((slot) => {
                      const active = selectedSlot?.starts_at === slot.starts_at;
                      return (
                        <button
                          key={slot.starts_at}
                          type="button"
                          onClick={() => setSelectedSlot(slot)}
                          className={`h-11 rounded-xl text-sm font-semibold tabular-nums border transition ${
                            active
                              ? "bg-amber-600 text-white border-amber-600 shadow-sm"
                              : "bg-stone-50 text-zinc-800 border-stone-200 hover:border-amber-500 hover:bg-amber-50/40"
                          }`}
                        >
                          {slot.label}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            </section>

            {/* Dados do cliente */}
            <section className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-stone-200/80 space-y-3.5">
              <StepHeader step={customerStep} title="Seus dados" />

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-zinc-600 mb-1.5">
                    Seu nome
                  </label>
                  <input
                    type="text"
                    required
                    minLength={2}
                    maxLength={120}
                    value={customerName}
                    onChange={(e) => setCustomerName(e.target.value)}
                    placeholder="Ex: João Silva"
                    autoComplete="name"
                    className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm focus:outline-none focus:ring-2 focus:ring-amber-500 focus:border-amber-500"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-zinc-600 mb-1.5">
                    WhatsApp (com DDD)
                  </label>
                  <input
                    type="tel"
                    required
                    inputMode="numeric"
                    value={customerPhone}
                    onChange={(e) => setCustomerPhone(maskBrPhone(e.target.value))}
                    placeholder="(11) 98888-7777"
                    autoComplete="tel"
                    className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm tabular-nums focus:outline-none focus:ring-2 focus:ring-amber-500 focus:border-amber-500"
                  />
                </div>
              </div>

              {/* Honeypot anti-bot oculto */}
              <div className="hidden" aria-hidden="true">
                <label>Website</label>
                <input
                  type="text"
                  tabIndex={-1}
                  autoComplete="off"
                  value={website}
                  onChange={(e) => setWebsite(e.target.value)}
                />
              </div>

              {shop.turnstile_site_key && (
                <TurnstileWidget
                  ref={turnstileRef}
                  siteKey={shop.turnstile_site_key}
                  onToken={setTurnstileToken}
                />
              )}

              {selectedSlot && selectedBarber && selectedService && (
                <div className="bg-amber-50 border border-amber-200 rounded-xl px-4 py-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-bold text-xs sm:text-sm text-amber-950 truncate">
                      {selectedService.name} • {selectedBarber.name}
                    </p>
                    <p className="text-xs text-amber-800 mt-0.5 flex items-center gap-1 tabular-nums">
                      <Calendar className="w-3.5 h-3.5 shrink-0" />
                      <span>
                        {formatIsoDateShort(selectedDate)} às {selectedSlot.label}
                      </span>
                    </p>
                  </div>
                  <span className="font-extrabold text-sm text-amber-950 tabular-nums shrink-0">
                    {formatPrice(selectedService.price_cents)}
                  </span>
                </div>
              )}

              {submitError && (
                <div className="bg-red-50 border border-red-200 text-red-700 text-xs rounded-xl p-3 flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{submitError}</span>
                </div>
              )}

              <button
                type="submit"
                disabled={
                  submitting ||
                  !selectedSlot ||
                  !customerName.trim() ||
                  !customerPhone ||
                  (Boolean(shop.turnstile_site_key) && !turnstileToken)
                }
                className="w-full h-12 bg-amber-600 hover:bg-amber-500 disabled:bg-stone-200 disabled:text-zinc-400 text-white font-bold rounded-xl text-sm sm:text-base shadow-sm transition"
              >
                {submitting ? "Confirmando..." : "Confirmar Agendamento"}
              </button>

              <p className="text-[11px] leading-relaxed text-zinc-500 text-center">
                Seu nome e WhatsApp são usados apenas para a barbearia gerenciar este agendamento e
                falar com você sobre ele.{" "}
                <Link to="/privacidade" className="underline hover:text-zinc-700">
                  Privacidade
                </Link>
              </p>
            </section>
          </form>
        )}
      </main>
    </div>
  );
}
