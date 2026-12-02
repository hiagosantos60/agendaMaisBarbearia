import { Link, useNavigate } from "react-router-dom";
import { ShieldCheck } from "lucide-react";

// Modelo simples de aviso de privacidade (LGPD). Revise o texto antes de usar comercialmente.
export function PrivacyPage() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-stone-100 px-4 py-8">
      <article className="max-w-xl mx-auto bg-white rounded-2xl border border-stone-200 shadow-sm p-6 space-y-4 text-sm text-zinc-700 leading-relaxed">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-amber-600" />
          <h1 className="font-bold text-lg text-zinc-900">Aviso de Privacidade</h1>
        </div>

        <section className="space-y-1.5">
          <h2 className="font-semibold text-zinc-900">Quais dados coletamos</h2>
          <p>
            Ao agendar, você informa seu <strong>nome</strong> e seu <strong>WhatsApp</strong>.
            Também registramos o serviço, o profissional e o horário escolhidos. Por segurança,
            o endereço IP é usado temporariamente para evitar abusos e não é armazenado no banco
            de dados.
          </p>
        </section>

        <section className="space-y-1.5">
          <h2 className="font-semibold text-zinc-900">Para que usamos</h2>
          <p>
            Exclusivamente para que a barbearia gerencie o seu agendamento e fale com você sobre
            ele (confirmar, remarcar ou cancelar). Não vendemos nem compartilhamos seus dados com
            terceiros para publicidade.
          </p>
        </section>

        <section className="space-y-1.5">
          <h2 className="font-semibold text-zinc-900">Quem tem acesso</h2>
          <p>
            Apenas a equipe da barbearia em que você agendou. A plataforma de agendamento atua como
            operadora dos dados em nome da barbearia.
          </p>
        </section>

        <section className="space-y-1.5">
          <h2 className="font-semibold text-zinc-900">Por quanto tempo</h2>
          <p>
            O histórico de agendamentos é mantido por até 2 anos; depois disso, é excluído.
          </p>
        </section>

        <section className="space-y-1.5">
          <h2 className="font-semibold text-zinc-900">Seus direitos</h2>
          <p>
            Você pode pedir a correção ou a exclusão dos seus dados a qualquer momento, falando
            diretamente com a barbearia pelo WhatsApp informado na página de agendamento.
          </p>
        </section>

        <div className="pt-2 flex gap-3">
          <button
            type="button"
            onClick={() => navigate(-1)}
            className="h-10 px-4 rounded-xl bg-zinc-900 text-white text-sm font-semibold"
          >
            Voltar
          </button>
          <Link to="/" className="h-10 px-4 rounded-xl border border-stone-300 text-sm font-semibold flex items-center">
            Início
          </Link>
        </div>
      </article>
    </div>
  );
}
