import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AlertCircle, Lock, Scissors } from "lucide-react";
import { api, ApiError } from "../api/client";
import { rememberSlug, STORAGE_KEYS } from "../utils/format";

export function AdminLoginPage() {
  const { slug = "barbearia-demo" } = useParams();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const me = await api.login({ slug, email: email.trim(), password });
      rememberSlug(STORAGE_KEYS.lastAdminSlug, me.barbershop_slug);
      navigate(`/${me.barbershop_slug}/admin`, { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao entrar. Tente novamente.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-zinc-950 flex items-center justify-center px-4 py-10">
      <div className="w-full max-w-sm bg-white rounded-2xl p-6 shadow-xl space-y-5">
        <div className="text-center space-y-2">
          <div className="w-12 h-12 rounded-2xl bg-zinc-900 text-amber-400 flex items-center justify-center mx-auto">
            <Scissors className="w-6 h-6" />
          </div>
          <h1 className="text-xl font-bold text-zinc-900">Painel da Equipe</h1>
          <p className="text-xs text-zinc-500">Acesso de barbeiros e gerentes ({slug})</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3.5">
          <div>
            <label className="block text-xs font-semibold text-zinc-600 mb-1.5">E-mail</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="seu@email.com"
              autoComplete="email"
              className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm focus:outline-none focus:ring-2 focus:ring-amber-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-zinc-600 mb-1.5">Senha</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••"
              autoComplete="current-password"
              className="w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm focus:outline-none focus:ring-2 focus:ring-amber-500"
            />
          </div>

          {error && (
            <div className="bg-red-50 border border-red-200 text-red-700 text-xs rounded-xl p-3 flex items-start gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full h-11 flex items-center justify-center gap-2 bg-zinc-900 hover:bg-zinc-800 text-white font-semibold rounded-xl text-sm transition"
          >
            <Lock className="w-4 h-4" />
            <span>{loading ? "Entrando..." : "Entrar no Painel"}</span>
          </button>
        </form>

        <div className="text-center pt-1">
          <Link to={`/${slug}`} className="text-xs font-medium text-zinc-500 hover:text-amber-700">
            Voltar para tela de agendamento público
          </Link>
        </div>
      </div>
    </div>
  );
}
