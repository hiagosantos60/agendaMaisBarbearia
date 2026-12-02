import { useState } from "react";
import { KeyRound } from "lucide-react";
import { api, ApiError } from "../../api/client";

export function ChangePasswordCard() {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; text: string } | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setFeedback(null);
    if (newPassword.length < 8) {
      setFeedback({ ok: false, text: "A nova senha precisa ter pelo menos 8 caracteres." });
      return;
    }
    if (newPassword !== confirmPassword) {
      setFeedback({ ok: false, text: "A confirmação não confere com a nova senha." });
      return;
    }
    setSaving(true);
    try {
      const res = await api.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setFeedback({ ok: true, text: res.message });
    } catch (err) {
      setFeedback({
        ok: false,
        text: err instanceof ApiError ? err.message : "Erro ao alterar a senha.",
      });
    } finally {
      setSaving(false);
    }
  }

  const inputClass = "w-full h-11 rounded-xl border border-stone-300 px-3.5 text-sm";

  return (
    <section className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-stone-200 space-y-3">
      <div className="flex items-center gap-2">
        <KeyRound className="w-4 h-4 text-amber-600" />
        <h3 className="font-bold text-sm text-zinc-900">Alterar minha senha</h3>
      </div>
      <form onSubmit={handleSubmit} className="space-y-2.5">
        <input
          type="password"
          required
          autoComplete="current-password"
          placeholder="Senha atual"
          value={currentPassword}
          onChange={(e) => setCurrentPassword(e.target.value)}
          className={inputClass}
        />
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          <input
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
            placeholder="Nova senha (mín. 8)"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            className={inputClass}
          />
          <input
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
            placeholder="Repita a nova senha"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            className={inputClass}
          />
        </div>
        {feedback && (
          <p
            className={`text-xs rounded-xl p-3 border ${
              feedback.ok
                ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                : "bg-red-50 border-red-200 text-red-700"
            }`}
          >
            {feedback.text}
          </p>
        )}
        <button
          type="submit"
          disabled={saving}
          className="w-full h-11 bg-zinc-900 hover:bg-zinc-800 disabled:opacity-60 text-white font-bold rounded-xl text-sm transition"
        >
          {saving ? "Salvando..." : "Salvar nova senha"}
        </button>
      </form>
    </section>
  );
}
