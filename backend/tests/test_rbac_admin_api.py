import time as pytime

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli.seed import seed_barbershop
from app.core.security import create_form_token


async def _login(client: httpx.AsyncClient, slug: str, email: str, password: str) -> dict:
    resp = await client.post(
        "/api/auth/login",
        json={"slug": slug, "email": email, "password": password},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_rbac_barber_vs_manager_and_global_holiday(
    client: httpx.AsyncClient, seeded_shop: str
):
    # Sem autenticacao -> 401
    unauth = await client.get("/api/admin/appointments")
    assert unauth.status_code == 401

    shop = (await client.get(f"/api/public/{seeded_shop}")).json()
    barber_manager = shop["barbers"][0]  # Carlos Gerente
    barber_staff = shop["barbers"][1]  # Lucas Mendes
    service = shop["services"][0]

    # Busca um dia aberto e agenda 1 cliente com cada barbeiro
    days = (
        await client.get(
            f"/api/public/{seeded_shop}/available-days",
            params={"barber_id": barber_manager["id"], "service_id": service["id"]},
        )
    ).json()
    open_day = next(d for d in days if d["available_count"] >= 2)
    slots_1 = (
        await client.get(
            f"/api/public/{seeded_shop}/availability",
            params={
                "barber_id": barber_manager["id"],
                "service_id": service["id"],
                "date": open_day["date"],
            },
        )
    ).json()

    r_b1 = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber_manager["id"],
            "service_id": service["id"],
            "starts_at": slots_1[0]["starts_at"],
            "customer_name": "Cliente do Gerente",
            "customer_phone": "(11) 98444-1111",
            "form_token": create_form_token(seeded_shop, issued_at=pytime.time() - 10),
            "website": "",
        },
        headers={"x-forwarded-for": "10.1.0.1"},
    )
    assert r_b1.status_code == 201

    r_b2 = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber_staff["id"],
            "service_id": service["id"],
            "starts_at": slots_1[0]["starts_at"],
            "customer_name": "Cliente do Lucas",
            "customer_phone": "(11) 98444-2222",
            "form_token": create_form_token(seeded_shop, issued_at=pytime.time() - 10),
            "website": "",
        },
        headers={"x-forwarded-for": "10.1.0.2"},
    )
    assert r_b2.status_code == 201

    # --- LOGIN COMO BARBEIRO (Lucas) ---
    me_barber = await _login(client, seeded_shop, f"barbeiro@{seeded_shop}.com", "barbeiro123")
    assert me_barber["role"] == "barber"

    # Barbeiro ve APENAS o proprio agendamento
    appts_barber = (
        await client.get(
            "/api/admin/appointments",
            params={"start_date": open_day["date"], "end_date": open_day["date"]},
        )
    ).json()
    assert len(appts_barber) == 1
    assert appts_barber[0]["customer_name"] == "Cliente do Lucas"
    lucas_appt_id = appts_barber[0]["id"]

    # Barbeiro NAO pode filtrar agenda de outro barbeiro (403)
    forbidden_list = await client.get(
        "/api/admin/appointments",
        params={
            "start_date": open_day["date"],
            "end_date": open_day["date"],
            "barber_id": barber_manager["id"],
        },
    )
    assert forbidden_list.status_code == 403

    # Barbeiro NAO pode criar feriado global nem cadastrar barbeiros nem servicos (403)
    r_forb_global = await client.post(
        "/api/admin/blocked-slots",
        json={
            "scope": "barbershop",
            "mode": "full_day",
            "start_date": open_day["date"],
            "reason": "Tentativa indevida",
        },
    )
    assert r_forb_global.status_code == 403

    r_forb_create_barber = await client.post(
        "/api/admin/barbers",
        json={
            "name": "Novo",
            "email": "novo@teste.com",
            "password": "password123",
        },
    )
    assert r_forb_create_barber.status_code == 403

    r_forb_service = await client.post(
        "/api/admin/services",
        json={"name": "Sobrancelha", "duration_minutes": 15, "price_cents": 1500},
    )
    assert r_forb_service.status_code == 403

    # Barbeiro PODE cancelar seu proprio horario -> libera imediatamente na agenda publica!
    r_cancel = await client.patch(
        f"/api/admin/appointments/{lucas_appt_id}/status",
        json={"status": "cancelled"},
    )
    assert r_cancel.status_code == 200
    assert r_cancel.json()["status"] == "cancelled"

    slots_after_cancel = (
        await client.get(
            f"/api/public/{seeded_shop}/availability",
            params={
                "barber_id": barber_staff["id"],
                "service_id": service["id"],
                "date": open_day["date"],
            },
        )
    ).json()
    assert any(s["starts_at"] == slots_1[0]["starts_at"] for s in slots_after_cancel)

    # Barbeiro PODE bloquear um telefone abusivo -> telefone e impedido de agendar
    r_block_phone = await client.post(
        "/api/admin/blocked-phones",
        json={"phone": "(11) 98555-6666", "reason": "Spam"},
    )
    assert r_block_phone.status_code == 201

    r_blocked_attempt = await client.post(
        f"/api/public/{seeded_shop}/appointments",
        json={
            "barber_id": barber_staff["id"],
            "service_id": service["id"],
            "starts_at": slots_1[0]["starts_at"],
            "customer_name": "Bloqueado",
            "customer_phone": "(11) 98555-6666",
            "form_token": create_form_token(seeded_shop, issued_at=pytime.time() - 10),
            "website": "",
        },
        headers={"x-forwarded-for": "10.1.0.5"},
    )
    assert r_blocked_attempt.status_code == 403

    # --- LOGIN COMO GERENTE (Carlos) ---
    await client.post("/api/auth/logout")
    me_manager = await _login(client, seeded_shop, "gerente@barbearia-teste.com", "gerente123")
    assert me_manager["role"] == "manager"

    # Gerente ve TODAS as agendas
    all_appts = (
        await client.get(
            "/api/admin/appointments",
            params={"start_date": open_day["date"], "end_date": open_day["date"]},
        )
    ).json()
    assert len(all_appts) == 2

    # Gerente cria novo barbeiro com login proprio
    r_new_barber = await client.post(
        "/api/admin/barbers",
        json={
            "name": "Pedro Navalha",
            "phone": "11986667777",
            "email": "pedro@barbearia-teste.com",
            "password": "pedro123",
        },
    )
    assert r_new_barber.status_code == 201

    # Gerente cria feriado global na data aberta -> ZERA disponibilidade de TODOS os barbeiros
    r_holiday = await client.post(
        "/api/admin/blocked-slots",
        json={
            "scope": "barbershop",
            "mode": "full_day",
            "start_date": open_day["date"],
            "reason": "Feriado Municipal",
        },
    )
    assert r_holiday.status_code == 201
    assert r_holiday.json()["is_global"] is True

    for b_id in [barber_manager["id"], barber_staff["id"], r_new_barber.json()["id"]]:
        avail = (
            await client.get(
                f"/api/public/{seeded_shop}/availability",
                params={"barber_id": b_id, "service_id": service["id"], "date": open_day["date"]},
            )
        ).json()
        assert avail == []

    # Novo barbeiro criado consegue fazer login com suas credenciais proprias
    await client.post("/api/auth/logout")
    me_pedro = await _login(client, seeded_shop, "pedro@barbearia-teste.com", "pedro123")
    assert me_pedro["role"] == "barber"
    assert me_pedro["name"] == "Pedro Navalha"

    # Gerente edita preco/nome e remove servico que ja tinha agendamento (mantendo historico)
    await client.post("/api/auth/logout")
    await _login(client, seeded_shop, "gerente@barbearia-teste.com", "gerente123")
    r_edit_svc = await client.patch(
        f"/api/admin/services/{service['id']}",
        json={"name": "Corte Premium", "price_cents": 5500, "duration_minutes": 40},
    )
    assert r_edit_svc.status_code == 200
    assert r_edit_svc.json()["name"] == "Corte Premium"
    assert r_edit_svc.json()["price_cents"] == 5500

    r_del_svc = await client.delete(f"/api/admin/services/{service['id']}")
    assert r_del_svc.status_code == 200

    # Agendamento antigo continua visivel na agenda com o snapshot preservado
    appts_after_del = (
        await client.get(
            "/api/admin/appointments",
            params={"start_date": open_day["date"], "end_date": open_day["date"]},
        )
    ).json()
    assert len(appts_after_del) == 2
    assert appts_after_del[0]["service_name"] == service["name"]


@pytest.mark.asyncio
async def test_multi_tenant_isolation_between_barbershops(
    client: httpx.AsyncClient, db_session: AsyncSession, seeded_shop: str
):
    await seed_barbershop(
        db_session,
        slug="barbearia-outra",
        name="Outra Barbearia",
        whatsapp="21999997777",
        address="Av Rio, 50",
        manager_name="Roberto",
        manager_email="gerente@outra.com",
        manager_password="outra123",
        include_second_barber=False,
    )

    other_shop = (await client.get("/api/public/barbearia-outra")).json()
    other_barber_id = other_shop["barbers"][0]["id"]

    # Login na barbearia 1 e tenta mexer no barbeiro da barbearia 2 -> 404
    await _login(client, seeded_shop, "gerente@barbearia-teste.com", "gerente123")
    r_cross = await client.get(f"/api/admin/barbers/{other_barber_id}/working-hours")
    assert r_cross.status_code == 404
