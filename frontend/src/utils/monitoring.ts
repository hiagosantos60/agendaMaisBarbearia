const recentFingerprints = new Map<string, number>();

export function reportClientError(payload: {
  source: "react_boundary" | "window_error" | "unhandled_rejection";
  message: string;
  stack?: string;
}): void {
  try {
    const fingerprint = `${payload.source}:${payload.message.slice(0, 120)}`;
    const now = Date.now();
    const last = recentFingerprints.get(fingerprint);
    if (last && now - last < 60_000) {
      return;
    }
    recentFingerprints.set(fingerprint, now);

    fetch("/api/monitoring/client-error", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      keepalive: true,
      body: JSON.stringify({
        source: payload.source,
        message: payload.message.slice(0, 500),
        url: window.location.href.slice(0, 500),
        stack: payload.stack?.slice(0, 1200),
        user_agent: navigator.userAgent.slice(0, 250),
      }),
    }).catch(() => {
      // Silencioso para nunca criar loop de erro no cliente
    });
  } catch {
    // ignora
  }
}

export function installGlobalErrorHandlers(): void {
  window.addEventListener("error", (event) => {
    const message = event.message || "Erro JavaScript não tratado";
    const stack = event.error instanceof Error ? event.error.stack : undefined;
    reportClientError({ source: "window_error", message, stack });
  });

  window.addEventListener("unhandledrejection", (event) => {
    const reason = event.reason;
    const message =
      reason instanceof Error
        ? reason.message
        : typeof reason === "string"
          ? reason
          : "Promise rejeitada sem tratamento";
    const stack = reason instanceof Error ? reason.stack : undefined;
    reportClientError({ source: "unhandled_rejection", message, stack });
  });
}
