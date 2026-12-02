import { Component, ErrorInfo, ReactNode } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { reportClientError } from "../utils/monitoring";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    reportClientError({
      source: "react_boundary",
      message: error.message || "Erro de renderização React",
      stack: [error.stack, info.componentStack].filter(Boolean).join("\n"),
    });
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-stone-100 flex items-center justify-center px-4">
          <div className="bg-white rounded-2xl border border-stone-200 shadow-sm p-6 max-w-sm w-full text-center space-y-3">
            <AlertCircle className="w-10 h-10 text-red-500 mx-auto" />
            <h1 className="font-bold text-lg text-zinc-900">Ops, algo deu errado</h1>
            <p className="text-sm text-zinc-600">
              Nosso suporte já recebeu um aviso automático. Tente recarregar a página.
            </p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="inline-flex items-center justify-center gap-2 h-11 px-5 rounded-xl bg-zinc-900 text-white text-sm font-semibold"
            >
              <RefreshCw className="w-4 h-4" />
              <span>Recarregar</span>
            </button>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
