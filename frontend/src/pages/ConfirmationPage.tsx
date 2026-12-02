import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import {
  CalendarPlus,
  CheckCircle2,
  MapPin,
  MessageCircle,
  Scissors,
  User,
} from "lucide-react";
import { api, PublicAppointment } from "../api/client";
import { formatPrice } from "../utils/format";

export function ConfirmationPage() {
  const { slug = "", token = "" } = useParams();
  const location = useLocation();
  const initialBooking = (location.state as { booking?: PublicAppointment } | null)?.booking;

  const [booking, setBooking] = useState<PublicAppointment | null>(initialBooking ?? null);
  const [loading, setLoading] = useState(!initialBooking);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (booking || !slug || !token) return;
    api
      .getPublicAppointment(slug, token)
      .then(setBooking)
      .catch(() => setError("Não foi possível encontrar este agendamento."))
      .finally(() => setLoading(false));
  }, [booking, slug, token]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-stone-100 text-sm text-zinc-500">
        Carregando confirmação...
      </div>
    );
  }

  if (error || !booking) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-stone-100 px-4">
        <div className="bg-white rounded-2xl p-6 max-w-sm w-full text-center space-y-3 shadow-sm border border-stone-200">
          <p className="font-semibold text-zinc-900">{error || "Agendamento não encontrado."}</p>
          <Link
            to={`/${slug}`}
            className="inline-flex items-center justify-center h-10 bg-amber-600 text-white text-sm font-semibold px-4 rounded-xl"
          >
            Fazer novo agendamento
          </Link>
        </div>
      </div>
    );
  }

  const isCancelled = booking.status === "cancelled";

  return (
    <div className="min-h-screen bg-stone-100 flex items-center justify-center px-4 py-8">
      <div className="max-w-md w-full space-y-4">
        <div className="bg-white rounded-2xl p-6 shadow-sm border border-stone-200 text-center space-y-4">
          <div
            className={`w-14 h-14 rounded-2xl mx-auto flex items-center justify-center ${
              isCancelled ? "bg-red-100 text-red-600" : "bg-emerald-100 text-emerald-600"
            }`}
          >
            <CheckCircle2 className="w-8 h-8" />
          </div>

          <div className="space-y-1">
            <h1 className="text-xl font-bold text-zinc-900">
              {isCancelled ? "Horário Cancelado" : "Agendamento Confirmado!"}
            </h1>
            <p className="text-sm text-zinc-600">
              {isCancelled
                ? "Este agendamento foi cancelado pela barbearia."
                : `Te esperamos, ${booking.customer_name}! O barbeiro já foi notificado.`}
            </p>
          </div>

          <div className="bg-stone-50 border border-stone-200 rounded-xl p-4 text-left space-y-2.5 text-sm">
            <div className="flex items-center justify-between gap-2">
              <span className="text-zinc-500 text-xs">Data e horário</span>
              <span className="font-bold text-zinc-900 tabular-nums">
                {booking.date_local_label} às {booking.starts_at_local_label}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-zinc-500 text-xs flex items-center gap-1.5">
                <User className="w-3.5 h-3.5" /> Barbeiro
              </span>
              <span className="font-semibold text-zinc-900">{booking.barber_name}</span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-zinc-500 text-xs flex items-center gap-1.5">
                <Scissors className="w-3.5 h-3.5" /> Serviço
              </span>
              <span className="font-semibold text-zinc-900 tabular-nums">
                {booking.service_name} ({formatPrice(booking.price_cents)})
              </span>
            </div>
            {booking.barbershop_address && (
              <div className="pt-2.5 border-t border-stone-200 flex items-start gap-1.5 text-xs text-zinc-500">
                <MapPin className="w-3.5 h-3.5 shrink-0 mt-0.5 text-amber-600" />
                <span>
                  {booking.barbershop_name} — {booking.barbershop_address}
                </span>
              </div>
            )}
          </div>

          {!isCancelled && (
            <div className="space-y-2.5 pt-1">
              <a
                href={booking.ics_download_url}
                className="w-full h-11 flex items-center justify-center gap-2 bg-zinc-900 hover:bg-zinc-800 text-white font-semibold rounded-xl text-sm transition"
              >
                <CalendarPlus className="w-4 h-4" />
                <span>Adicionar ao Calendário</span>
              </a>

              <a
                href={booking.whatsapp_contact_url}
                target="_blank"
                rel="noreferrer"
                className="w-full h-11 flex items-center justify-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white font-semibold rounded-xl text-sm transition px-3"
              >
                <MessageCircle className="w-4 h-4 shrink-0" />
                <span>Remarcar ou cancelar pelo WhatsApp</span>
              </a>
            </div>
          )}

          <p className="text-[11px] text-zinc-500 leading-relaxed">
            Cancelamentos e alterações de horário são feitos diretamente com a barbearia pelo
            WhatsApp acima.
          </p>
        </div>

        <div className="text-center">
          <Link
            to={`/${booking.barbershop_slug}`}
            className="text-xs font-semibold text-amber-700 hover:underline"
          >
            Voltar para {booking.barbershop_name}
          </Link>
        </div>
      </div>
    </div>
  );
}
