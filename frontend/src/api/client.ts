export interface PublicBarber {
  id: string;
  name: string;
  sort_order: number;
}

export interface PublicService {
  id: string;
  name: string;
  duration_minutes: number;
  price_cents: number;
  sort_order: number;
}

export interface PublicBarbershop {
  id: string;
  slug: string;
  name: string;
  whatsapp_phone: string;
  address: string | null;
  timezone: string;
  booking_horizon_days: number;
  barbers: PublicBarber[];
  services: PublicService[];
  form_token: string;
  turnstile_site_key: string;
}

export interface DaySummary {
  date: string;
  weekday: number;
  is_open: boolean;
  available_count: number;
}

export interface TimeSlot {
  starts_at: string;
  ends_at: string;
  label: string;
}

export interface PublicAppointment {
  public_token: string;
  barbershop_slug: string;
  barbershop_name: string;
  barbershop_address: string | null;
  barber_name: string;
  service_name: string;
  price_cents: number;
  starts_at: string;
  ends_at: string;
  starts_at_local_label: string;
  date_local_label: string;
  customer_name: string;
  customer_phone_display: string;
  status: string;
  whatsapp_contact_url: string;
  ics_download_url: string;
}

export interface AuthMe {
  user_id: string;
  name: string;
  email: string;
  role: "manager" | "barber";
  barbershop_id: string;
  barbershop_slug: string;
  barbershop_name: string;
  barber_id: string | null;
  barber_name: string | null;
}

export interface AdminAppointment {
  id: string;
  barber_id: string;
  barber_name: string;
  service_id: string | null;
  service_name: string;
  price_cents: number;
  starts_at: string;
  ends_at: string;
  local_date: string;
  local_time: string;
  customer_name: string;
  customer_phone: string;
  customer_phone_display: string;
  whatsapp_url: string;
  status: "confirmed" | "cancelled" | "completed" | "no_show";
  source: "online" | "manual";
  notes: string | null;
  created_at: string;
}

export interface WorkingHoursDay {
  weekday: number;
  is_open: boolean;
  open_time: string;
  close_time: string;
  break_start: string | null;
  break_end: string | null;
}

export interface BlockedSlot {
  id: string;
  barber_id: string | null;
  barber_name: string | null;
  is_global: boolean;
  starts_at: string;
  ends_at: string;
  all_day: boolean;
  local_label: string;
  reason: string | null;
  conflicting_appointments?: number;
}

export interface AdminBarber {
  id: string;
  user_id: string | null;
  name: string;
  phone: string | null;
  email: string | null;
  role: string | null;
  is_active: boolean;
  sort_order: number;
  telegram_connected: boolean;
}

export interface AdminService {
  id: string;
  name: string;
  duration_minutes: number;
  price_cents: number;
  sort_order: number;
  is_active: boolean;
}

export interface BarbershopSettings {
  id: string;
  slug: string;
  name: string;
  whatsapp_phone: string;
  address: string | null;
  timezone: string;
  slot_interval_minutes: number;
  booking_horizon_days: number;
  min_lead_time_minutes: number;
  max_active_bookings_per_phone: number;
  notify_manager_on_all_bookings: boolean;
  barbershop_telegram_connected: boolean;
  barber_telegram_connected: boolean;
  telegram_bot_username: string;
  telegram_bot_configured: boolean;
}

export interface BlockedPhone {
  id: string;
  phone: string;
  phone_display: string;
  reason: string | null;
  created_at: string;
}

export interface TelegramLink {
  link_token: string;
  deep_link_url: string | null;
  bot_username: string;
  bot_configured: boolean;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };

  const response = await fetch(path, {
    credentials: "include",
    ...options,
    headers,
  });

  if (!response.ok) {
    let message = `Erro inesperado (${response.status}).`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (Array.isArray(body.detail) && body.detail[0]?.msg) {
        message = body.detail[0].msg;
      }
    } catch {
      // ignora erro ao decodificar JSON
    }
    throw new ApiError(response.status, message);
  }

  return response.json() as Promise<T>;
}

export const api = {
  // Public
  getBarbershop: (slug: string) => request<PublicBarbershop>(`/api/public/${slug}`),
  getAvailableDays: (slug: string, barberId: string, serviceId: string) =>
    request<DaySummary[]>(
      `/api/public/${slug}/available-days?barber_id=${encodeURIComponent(barberId)}&service_id=${encodeURIComponent(serviceId)}`
    ),
  getAvailability: (slug: string, barberId: string, serviceId: string, date: string) =>
    request<TimeSlot[]>(
      `/api/public/${slug}/availability?barber_id=${encodeURIComponent(barberId)}&service_id=${encodeURIComponent(serviceId)}&date=${encodeURIComponent(date)}`
    ),
  createPublicAppointment: (
    slug: string,
    body: {
      barber_id: string;
      service_id: string;
      starts_at: string;
      customer_name: string;
      customer_phone: string;
      form_token: string;
      website: string;
      turnstile_token?: string | null;
    }
  ) =>
    request<PublicAppointment>(`/api/public/${slug}/appointments`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getPublicAppointment: (slug: string, token: string) =>
    request<PublicAppointment>(`/api/public/${slug}/appointments/${token}`),

  // Auth
  login: (body: { slug: string; email: string; password: string }) =>
    request<AuthMe>("/api/auth/login", { method: "POST", body: JSON.stringify(body) }),
  logout: () => request<{ message: string }>("/api/auth/logout", { method: "POST" }),
  getMe: () => request<AuthMe>("/api/auth/me"),
  changePassword: (body: { current_password: string; new_password: string }) =>
    request<{ message: string }>("/api/auth/change-password", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // Admin
  listAppointments: (params: { start_date: string; end_date: string; barber_id?: string }) => {
    const qs = new URLSearchParams({
      start_date: params.start_date,
      end_date: params.end_date,
    });
    if (params.barber_id) qs.set("barber_id", params.barber_id);
    return request<AdminAppointment[]>(`/api/admin/appointments?${qs.toString()}`);
  },
  createManualAppointment: (body: {
    barber_id?: string | null;
    service_id: string;
    starts_at: string;
    customer_name: string;
    customer_phone: string;
    notes?: string;
  }) =>
    request<AdminAppointment>("/api/admin/appointments", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateAppointmentStatus: (
    id: string,
    status: "confirmed" | "cancelled" | "completed" | "no_show"
  ) =>
    request<AdminAppointment>(`/api/admin/appointments/${id}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),

  listBarbers: () => request<AdminBarber[]>("/api/admin/barbers"),
  createBarber: (body: { name: string; phone?: string; email: string; password: string }) =>
    request<AdminBarber>("/api/admin/barbers", { method: "POST", body: JSON.stringify(body) }),
  updateBarber: (
    id: string,
    body: { name?: string; phone?: string; is_active?: boolean; new_password?: string }
  ) =>
    request<AdminBarber>(`/api/admin/barbers/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  getWorkingHours: (barberId: string) =>
    request<WorkingHoursDay[]>(`/api/admin/barbers/${barberId}/working-hours`),
  updateWorkingHours: (barberId: string, days: WorkingHoursDay[], apply_to_all = false) =>
    request<WorkingHoursDay[]>(`/api/admin/barbers/${barberId}/working-hours`, {
      method: "PUT",
      body: JSON.stringify({ days, apply_to_all }),
    }),

  listBlockedSlots: (barberId?: string) => {
    const qs = barberId ? `?barber_id=${encodeURIComponent(barberId)}` : "";
    return request<BlockedSlot[]>(`/api/admin/blocked-slots${qs}`);
  },
  createBlockedSlot: (body: {
    scope: "barber" | "barbershop";
    barber_id?: string | null;
    mode: "time_range" | "full_day" | "date_range";
    start_date: string;
    end_date?: string | null;
    start_time?: string | null;
    end_time?: string | null;
    reason?: string;
  }) =>
    request<BlockedSlot>("/api/admin/blocked-slots", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  deleteBlockedSlot: (id: string) =>
    request<{ message: string }>(`/api/admin/blocked-slots/${id}`, { method: "DELETE" }),

  listServices: () => request<AdminService[]>("/api/admin/services"),
  createService: (body: { name: string; duration_minutes: number; price_cents: number }) =>
    request<AdminService>("/api/admin/services", { method: "POST", body: JSON.stringify(body) }),
  updateService: (
    id: string,
    body: { name?: string; duration_minutes?: number; price_cents?: number; is_active?: boolean }
  ) =>
    request<AdminService>(`/api/admin/services/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  deleteService: (id: string) =>
    request<{ message: string }>(`/api/admin/services/${id}`, {
      method: "DELETE",
    }),

  getSettings: () => request<BarbershopSettings>("/api/admin/settings"),
  updateSettings: (body: Partial<BarbershopSettings>) =>
    request<BarbershopSettings>("/api/admin/settings", {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  listBlockedPhones: () => request<BlockedPhone[]>("/api/admin/blocked-phones"),
  blockPhone: (body: { phone: string; reason?: string }) =>
    request<BlockedPhone>("/api/admin/blocked-phones", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  unblockPhone: (id: string) =>
    request<{ message: string }>(`/api/admin/blocked-phones/${id}`, { method: "DELETE" }),

  createTelegramLinkToken: (target: "barber" | "barbershop", barberId?: string | null) =>
    request<TelegramLink>("/api/admin/telegram/link-token", {
      method: "POST",
      body: JSON.stringify({ target, barber_id: barberId || null }),
    }),
  verifyTelegramLink: (target: "barber" | "barbershop", barberId?: string | null) =>
    request<{ message: string }>("/api/admin/telegram/verify", {
      method: "POST",
      body: JSON.stringify({ target, barber_id: barberId || null }),
    }),
  setTelegramManualChatId: (
    target: "barber" | "barbershop",
    chatId: string,
    barberId?: string | null
  ) =>
    request<{ message: string }>("/api/admin/telegram/manual-chat-id", {
      method: "POST",
      body: JSON.stringify({ target, chat_id: chatId, barber_id: barberId || null }),
    }),
  testTelegram: (target: "barber" | "barbershop", barberId?: string | null) =>
    request<{ message: string }>("/api/admin/telegram/test", {
      method: "POST",
      body: JSON.stringify({ target, barber_id: barberId || null }),
    }),
};
