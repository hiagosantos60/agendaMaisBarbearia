import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  Calendar,
  CalendarOff,
  Clock,
  ExternalLink,
  LogOut,
  Settings,
  UserCog,
} from "lucide-react";
import {
  AdminBarber,
  AdminService,
  api,
  AuthMe,
  BarbershopSettings,
} from "../api/client";
import { AgendaTab } from "../components/admin/AgendaTab";
import { BlockedSlotsTab } from "../components/admin/BlockedSlotsTab";
import { ManagementTab } from "../components/admin/ManagementTab";
import { RoutineTab } from "../components/admin/RoutineTab";
import { TelegramAndSecurityTab } from "../components/admin/TelegramAndSecurityTab";
import { rememberSlug, STORAGE_KEYS } from "../utils/format";

type TabId = "agenda" | "blocks" | "routine" | "manage" | "telegram";

export function AdminDashboard() {
  const { slug = "" } = useParams();
  const navigate = useNavigate();

  const [me, setMe] = useState<AuthMe | null>(null);
  const [barbers, setBarbers] = useState<AdminBarber[]>([]);
  const [services, setServices] = useState<AdminService[]>([]);
  const [settings, setSettings] = useState<BarbershopSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<TabId>("agenda");

  const loadAll = useCallback(async () => {
    try {
      const authMe = await api.getMe();
      setMe(authMe);
      rememberSlug(STORAGE_KEYS.lastAdminSlug, authMe.barbershop_slug);
      const [bList, sList, shopSettings] = await Promise.all([
        api.listBarbers(),
        api.listServices(),
        api.getSettings(),
      ]);
      setBarbers(bList);
      setServices(sList);
      setSettings(shopSettings);
    } catch {
      navigate(`/${slug || "barbearia-demo"}/admin/login`, { replace: true });
    } finally {
      setLoading(false);
    }
  }, [navigate, slug]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleLogout() {
    await api.logout();
    navigate(`/${me?.barbershop_slug || slug}/admin/login`, { replace: true });
  }

  if (loading || !me) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-stone-100 text-sm text-zinc-500">
        Carregando painel...
      </div>
    );
  }

  const isManager = me.role === "manager";
  const tabs: { id: TabId; label: string; icon: typeof Calendar }[] = [
    { id: "agenda", label: "Agenda", icon: Calendar },
    { id: "blocks", label: "Bloqueios", icon: CalendarOff },
    { id: "routine", label: "Rotina", icon: Clock },
    ...(isManager ? [{ id: "manage" as TabId, label: "Gestão", icon: Settings }] : []),
    { id: "telegram", label: "Conta", icon: UserCog },
  ];

  return (
    <div className="min-h-screen bg-stone-100 pb-24">
      <header className="bg-zinc-950 text-stone-100 border-b border-zinc-800 sticky top-0 z-30">
        <div className="max-w-2xl mx-auto px-4 sm:px-6 py-3.5 flex items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h1 className="font-bold text-base leading-tight truncate">{me.barbershop_name}</h1>
              <span
                className={`text-[10px] font-bold px-2 py-0.5 rounded-full shrink-0 ${
                  isManager ? "bg-amber-600 text-white" : "bg-zinc-800 text-zinc-300"
                }`}
              >
                {isManager ? "Gerente" : "Barbeiro"}
              </span>
            </div>
            <p className="text-xs text-zinc-400 mt-0.5 truncate">{me.name}</p>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <Link
              to={`/${me.barbershop_slug}`}
              className="flex items-center gap-1.5 text-xs font-medium bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-stone-200 px-3 h-9 rounded-xl transition"
              title="Ver link público"
            >
              <ExternalLink className="w-3.5 h-3.5 text-amber-400" />
              <span>Link</span>
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="w-9 h-9 rounded-xl bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-300 flex items-center justify-center transition"
              title="Sair"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-2xl mx-auto px-4 sm:px-6 pt-5">
        {activeTab === "agenda" && (
          <AgendaTab
            me={me}
            barbers={barbers}
            services={services}
            timezone={settings?.timezone}
          />
        )}
        {activeTab === "blocks" && (
          <BlockedSlotsTab me={me} barbers={barbers} timezone={settings?.timezone} />
        )}
        {activeTab === "routine" && <RoutineTab me={me} barbers={barbers} />}
        {activeTab === "manage" && isManager && (
          <ManagementTab
            barbers={barbers}
            services={services}
            settings={settings}
            onRefresh={loadAll}
          />
        )}
        {activeTab === "telegram" && (
          <TelegramAndSecurityTab me={me} settings={settings} onRefresh={loadAll} />
        )}
      </main>

      {/* Bottom navigation bar alinhada ao container principal */}
      <nav className="fixed bottom-0 inset-x-0 bg-white/95 backdrop-blur border-t border-stone-200 z-40">
        <div className="max-w-2xl mx-auto px-2 flex justify-around">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`flex-1 flex flex-col items-center justify-center py-2.5 text-[11px] font-semibold transition relative ${
                  active ? "text-amber-600" : "text-zinc-500 hover:text-zinc-800"
                }`}
              >
                {active && (
                  <span className="absolute top-0 left-1/2 -translate-x-1/2 w-8 h-0.5 rounded-full bg-amber-600" />
                )}
                <Icon className="w-5 h-5 mb-0.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
