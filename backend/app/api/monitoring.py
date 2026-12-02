from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.api.deps import get_client_ip
from app.services.monitoring import alert_dispatcher

router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])


class ClientErrorReport(BaseModel):
    source: str = Field(default="frontend", max_length=40)
    message: str = Field(..., min_length=1, max_length=500)
    url: str = Field(default="", max_length=500)
    stack: str | None = Field(default=None, max_length=1200)
    user_agent: str | None = Field(default=None, max_length=250)


@router.post("/client-error", status_code=status.HTTP_202_ACCEPTED)
async def report_client_error(
    payload: ClientErrorReport,
    request: Request,
    background_tasks: BackgroundTasks,
):
    client_ip = get_client_ip(request)
    if not alert_dispatcher.allow_client_report(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitos relatos de erro em pouco tempo.",
        )

    if not alert_dispatcher.allow_frontend_alert():
        # Aceita silenciosamente: o navegador nao precisa saber que o teto global foi atingido
        return {"accepted": False}

    fingerprint = f"frontend:{payload.source}:{payload.message[:120]}"
    details = [
        ("Origem", payload.source),
        ("URL", payload.url or "-"),
        ("Mensagem", payload.message),
    ]
    if payload.stack:
        first_lines = " | ".join(line.strip() for line in payload.stack.splitlines()[:3])
        details.append(("Stack", first_lines))
    if payload.user_agent:
        details.append(("Dispositivo", payload.user_agent))

    background_tasks.add_task(
        alert_dispatcher.send_alert,
        fingerprint=fingerprint,
        title="ERRO NO FRONTEND (CLIENTE)",
        details=details,
    )
    return {"accepted": True}
