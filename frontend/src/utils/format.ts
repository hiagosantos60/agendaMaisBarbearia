export const WEEKDAY_SHORT = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
export const MONTH_SHORT = [
  "Jan",
  "Fev",
  "Mar",
  "Abr",
  "Mai",
  "Jun",
  "Jul",
  "Ago",
  "Set",
  "Out",
  "Nov",
  "Dez",
];
export const WEEKDAY_FULL = [
  "Segunda-feira",
  "Terça-feira",
  "Quarta-feira",
  "Quinta-feira",
  "Sexta-feira",
  "Sábado",
  "Domingo",
];

export function formatPrice(priceCents: number): string {
  return (priceCents / 100).toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });
}

export function maskBrPhone(value: string): string {
  const digits = value.replace(/\D/g, "").slice(0, 11);
  if (digits.length <= 2) return digits;
  if (digits.length <= 6) return `(${digits.slice(0, 2)}) ${digits.slice(2)}`;
  if (digits.length <= 10) {
    return `(${digits.slice(0, 2)}) ${digits.slice(2, 6)}-${digits.slice(6)}`;
  }
  return `(${digits.slice(0, 2)}) ${digits.slice(2, 7)}-${digits.slice(7)}`;
}

export function formatIsoDateShort(isoDate: string): string {
  const [, month, day] = isoDate.split("-");
  return `${day}/${month}`;
}

export function formatYearMonthLabel(yearMonth: string): string {
  const [year, monthStr] = yearMonth.split("-");
  const monthIdx = Math.max(0, Math.min(11, Number(monthStr) - 1));
  return `${MONTH_SHORT[monthIdx]} ${year}`;
}

export function getInitials(name: string): string {
  // Ignora trechos sem letra no inicio, ex: "Carlos (Gerente)" -> "CG" em vez de "C("
  const parts = name
    .trim()
    .split(/\s+/)
    .map((part) => part.replace(/^[^\p{L}]+/u, ""))
    .filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

/** Data de hoje (YYYY-MM-DD) no fuso da barbearia, independente do fuso do aparelho. */
export function getTodayIsoInTz(timeZone?: string | null): string {
  if (!timeZone) return getTodayIsoLocal();
  try {
    return new Intl.DateTimeFormat("en-CA", {
      timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(new Date());
  } catch {
    return getTodayIsoLocal();
  }
}

export const BRAZIL_TIMEZONES: { value: string; label: string }[] = [
  { value: "America/Sao_Paulo", label: "Brasília (SP, RJ, MG, Sul, NE, GO, DF, PA, TO, AP)" },
  { value: "America/Manaus", label: "Amazonas, Roraima e Rondônia (−1h)" },
  { value: "America/Cuiaba", label: "Mato Grosso (−1h)" },
  { value: "America/Campo_Grande", label: "Mato Grosso do Sul (−1h)" },
  { value: "America/Rio_Branco", label: "Acre (−2h)" },
  { value: "America/Noronha", label: "Fernando de Noronha (+1h)" },
];

/** Persistencia leve para o PWA abrir direto no painel/pagina certa. */
export const STORAGE_KEYS = {
  lastAdminSlug: "agenda:lastAdminSlug",
  lastPublicSlug: "agenda:lastPublicSlug",
} as const;

export function rememberSlug(key: string, slug: string): void {
  try {
    if (slug) localStorage.setItem(key, slug);
  } catch {
    // modo privado / storage indisponivel
  }
}

export function readRememberedSlug(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function getTodayIsoLocal(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function addDaysIsoLocal(baseIso: string, days: number): string {
  const [y, m, d] = baseIso.split("-").map(Number);
  const dt = new Date(y, m - 1, d + days);
  const ny = dt.getFullYear();
  const nm = String(dt.getMonth() + 1).padStart(2, "0");
  const nd = String(dt.getDate()).padStart(2, "0");
  return `${ny}-${nm}-${nd}`;
}
