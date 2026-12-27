"""
Verifica PostgreSQL 17 (`test-smart`) per `v15.9.16` (`deps.py`: `current_user` staccato + `async def get_db`):
Punto 3 — Scritture complete (crea, modifica, elimina) per tutte le sezioni principali:
Agenda (eventi + task), Abitudini (habit + log), Note (giornaliere, mensili, annuali),
Spesa (lista + articolo + spunta acquisto), Film (aggiunta, modifica, log visione, rimozione),
Notifiche (creazione, lettura `read_at`, eliminazione), Profilo, Cambio password
(sia da impostazioni `scope=app` sia obbligatorio `scope=password_change`) e Disattivazione account.
"""
from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import patch

import httpx
from sqlalchemy import delete, select

import backend.core.database as core_db
from backend.core.deps import create_access_token
from backend.core.models import import_all_models

import_all_models()

from backend.domains.categories.models import UserCategory
from backend.domains.notifications.models import Interaction
from backend.domains.shopping.models import (
    InventoryBatch,
    ShoppingList,
    ShoppingListItem,
    ShoppingProduct,
)
from backend.domains.trackers.models import TMDBMovie, UserMovieLog, UserMovieTracking
from backend.domains.users.models import User
from backend.main import app
from backend.scripts.stress_env_guard import assert_test_smart_only
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart

_TEMP_USERNAME = "tmp_crud_verify_15_9_16"
_TEMP_EMAIL = "tmp_crud_verify_15_9_16@test-vita.it"
_TEMP_MOVIE_ID = 999_816_777
_TEMP_PROD_NAME = "tmp_crud_prod_15_9_16"


def cleanup_crud_test_user_and_entities() -> None:
    with core_db.SessionLocal() as db:
        assert_test_smart_only(db)
        db.execute(delete(UserMovieLog).where(UserMovieLog.movie_tmdb_id == _TEMP_MOVIE_ID))
        db.execute(delete(UserMovieTracking).where(UserMovieTracking.movie_tmdb_id == _TEMP_MOVIE_ID))
        db.execute(delete(TMDBMovie).where(TMDBMovie.tmdb_id == _TEMP_MOVIE_ID))

        u = db.scalar(select(User).where(User.username == _TEMP_USERNAME))
        if u is not None:
            uid = u.id
            list_ids = list(
                db.execute(select(ShoppingList.id).where(ShoppingList.owner_id == uid)).scalars().all()
            )
            if list_ids:
                item_ids = list(
                    db.execute(
                        select(ShoppingListItem.id).where(
                            ShoppingListItem.shopping_list_id.in_(list_ids)
                        )
                    ).scalars().all()
                )
                if item_ids:
                    db.execute(delete(InventoryBatch).where(InventoryBatch.list_item_id.in_(item_ids)))
                db.execute(
                    delete(ShoppingListItem).where(ShoppingListItem.shopping_list_id.in_(list_ids))
                )
                db.execute(delete(ShoppingList).where(ShoppingList.id.in_(list_ids)))
            db.execute(
                delete(ShoppingProduct).where(
                    (ShoppingProduct.created_by_user_id == uid)
                    | (ShoppingProduct.name_normalized == _TEMP_PROD_NAME)
                )
            )
            db.execute(
                delete(Interaction).where(
                    (Interaction.recipient_id == uid) | (Interaction.author_id == uid)
                )
            )
            db.execute(delete(UserCategory).where(UserCategory.user_id == uid))
            db.execute(delete(User).where(User.id == uid))
        else:
            db.execute(delete(ShoppingProduct).where(ShoppingProduct.name_normalized == _TEMP_PROD_NAME))
        db.commit()


def test_pg17_all_domains_crud_profile_and_password_changes() -> None:
    require_pg17_test_smart()
    cleanup_crud_test_user_and_entities()

    with core_db.SessionLocal() as db:
        fap = db.execute(select(User).where(User.username == "fap_distro")).scalar_one()
        fap_token = create_access_token({"sub": fap.username, "scope": "app"})

    try:
        async def _scenario() -> None:
            transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver", timeout=30.0
            ) as client:
                admin_hdrs = {"Authorization": f"Bearer {fap_token}"}

                r_reg = await client.post(
                    "/auth/register",
                    json={"username": _TEMP_USERNAME, "email": _TEMP_EMAIL, "password": "Password1!"},
                )
                assert r_reg.status_code == 201, r_reg.text
                temp_uid = r_reg.json()["id"]

                r_log1 = await client.post(
                    "/auth/login",
                    data={"username": _TEMP_USERNAME, "password": "Password1!"},
                )
                assert r_log1.status_code == 200, r_log1.text
                hdrs = {"Authorization": f"Bearer {r_log1.json()['access_token']}"}

                # 1) AGENDA: Eventi + Task
                r_ev = await client.post(
                    "/events",
                    headers=hdrs,
                    json={
                        "titolo": "Evento Test CRUD",
                        "data_inizio": "2026-12-28T10:00:00Z",
                        "data_fine": "2026-12-28T11:00:00Z",
                    },
                )
                assert r_ev.status_code in (200, 201), r_ev.text
                ev_id = r_ev.json()["id"]
                assert (
                    await client.patch(f"/events/{ev_id}", headers=hdrs, json={"titolo": "Evento Mod"})
                ).status_code == 200
                assert (await client.delete(f"/events/{ev_id}", headers=hdrs)).status_code in (200, 204)

                r_tk = await client.post("/tasks", headers=hdrs, json={"titolo": "Task Test CRUD"})
                assert r_tk.status_code in (200, 201), r_tk.text
                tk_id = r_tk.json()["id"]
                assert (
                    await client.patch(f"/tasks/{tk_id}", headers=hdrs, json={"fatto": True})
                ).status_code == 200
                assert (await client.delete(f"/tasks/{tk_id}", headers=hdrs)).status_code in (200, 204)

                # 2) ABITUDINI: Habit + Log
                r_hb = await client.post(
                    "/habits",
                    headers=hdrs,
                    json={
                        "titolo": "Bere acqua",
                        "tipo": "H",
                        "periods": [{"data_inizio": "2026-12-01", "target": 1}],
                    },
                )
                assert r_hb.status_code in (200, 201), r_hb.text
                hb_id = r_hb.json()["id"]
                assert (
                    await client.patch(f"/habits/{hb_id}", headers=hdrs, json={"titolo": "Bere 2L"})
                ).status_code == 200
                r_hl = await client.post(
                    f"/habit-log?habit_id={hb_id}",
                    headers=hdrs,
                    json={"data_riferimento": "2026-12-26"},
                )
                assert r_hl.status_code in (200, 201), r_hl.text
                assert (
                    await client.delete(f"/habit-log/{hb_id}/2026-12-26", headers=hdrs)
                ).status_code in (200, 204)
                assert (await client.delete(f"/habits/{hb_id}", headers=hdrs)).status_code in (200, 204)

                # 3) NOTE: Giornaliere, Mensili, Annuali
                r_de = await client.post(
                    "/daily-entries",
                    headers=hdrs,
                    json={"data_riferimento": "2026-12-26", "tipo": "N1", "testo": "Nota giorno"},
                )
                assert r_de.status_code == 201, r_de.text
                de_id = r_de.json()["id"]
                assert (
                    await client.patch(f"/daily-entries/{de_id}", headers=hdrs, json={"testo": "Nota mod"})
                ).status_code == 200
                assert (await client.delete(f"/daily-entries/{de_id}", headers=hdrs)).status_code in (200, 204)

                r_me = await client.post(
                    "/monthly-entries",
                    headers=hdrs,
                    json={"year": 2026, "month": 12, "monthly_type": "PM", "monthly_field": "Priorità"},
                )
                assert r_me.status_code == 201, r_me.text
                me_id = r_me.json()["id"]
                assert (
                    await client.patch(f"/monthly-entries/{me_id}", headers=hdrs, json={"monthly_field": "Mod"})
                ).status_code == 200
                assert (await client.delete(f"/monthly-entries/{me_id}", headers=hdrs)).status_code == 204

                r_ye = await client.post(
                    "/yearly-entries",
                    headers=hdrs,
                    json={"year": 2026, "yearly_type": "PR", "yearly_field": "Proposito"},
                )
                assert r_ye.status_code == 201, r_ye.text
                ye_id = r_ye.json()["id"]
                assert (
                    await client.patch(f"/yearly-entries/{ye_id}", headers=hdrs, json={"yearly_field": "Mod"})
                ).status_code == 200
                assert (await client.delete(f"/yearly-entries/{ye_id}", headers=hdrs)).status_code == 204

                # 4) SPESA: Lista + Articolo + Spunta/Rimozione + Elimina
                r_sl = await client.post(
                    "/shopping/lists", headers=hdrs, json={"name": "Lista CRUD", "visibility_id": 1}
                )
                assert r_sl.status_code == 201, r_sl.text
                sl_id = r_sl.json()["id"]
                r_si = await client.post(
                    "/shopping/items",
                    headers=hdrs,
                    json={"shopping_list_id": sl_id, "product_name": _TEMP_PROD_NAME, "quantity": 1},
                )
                assert r_si.status_code == 201, r_si.text
                si_id = r_si.json()["id"]
                assert (
                    await client.patch(
                        f"/shopping/items/{si_id}",
                        headers=hdrs,
                        json={"quantity": 3, "is_purchased": True},
                    )
                ).status_code == 200
                assert (
                    await client.patch(
                        f"/shopping/items/{si_id}", headers=hdrs, json={"is_purchased": False}
                    )
                ).status_code == 200
                assert (await client.delete(f"/shopping/items/{si_id}", headers=hdrs)).status_code in (200, 204)
                assert (await client.delete(f"/shopping/lists/{sl_id}", headers=hdrs)).status_code in (200, 204)

                # 5) FILM: Aggiunta, Modifica, Log Visione, Modifica Log, Rimozione
                async def _fake_movie_raw(tid: int) -> dict[str, Any]:
                    return {
                        "id": tid,
                        "title": "Film CRUD PG17",
                        "original_title": "Film CRUD PG17",
                        "runtime": 110,
                        "release_date": "2026-03-01",
                        "genres": [{"name": "Azione"}],
                        "credits": {"cast": [], "crew": []},
                        "watch/providers": {"results": {"IT": {}}},
                    }

                with patch(
                    "backend.domains.trackers.movie_service.fetch_tmdb_movie_detail_raw",
                    side_effect=_fake_movie_raw,
                ):
                    r_mv = await client.post(
                        "/trackers/movies",
                        headers=hdrs,
                        json={"tmdb_id": _TEMP_MOVIE_ID, "status": "to_watch"},
                    )
                assert r_mv.status_code == 201, r_mv.text
                assert (
                    await client.patch(
                        f"/trackers/movies/{_TEMP_MOVIE_ID}", headers=hdrs, json={"is_rewatching": True}
                    )
                ).status_code == 200
                r_ml = await client.post(
                    f"/trackers/movies/{_TEMP_MOVIE_ID}/logs",
                    headers=hdrs,
                    json={"rating": 8.5, "notes": "Ottimo"},
                )
                assert r_ml.status_code in (200, 201), r_ml.text
                ml_id = r_ml.json()["logs"][0]["id"]
                assert (
                    await client.patch(
                        f"/trackers/movies/logs/{ml_id}", headers=hdrs, json={"rating": 9.0, "notes": "Top"}
                    )
                ).status_code == 200
                assert (await client.delete(f"/trackers/movies/logs/{ml_id}", headers=hdrs)).status_code == 200
                assert (
                    await client.delete(f"/trackers/movies/{_TEMP_MOVIE_ID}", headers=hdrs)
                ).status_code in (200, 204)

                # 6) NOTIFICHE & SOCIAL: Amicizia, Messaggio effimero (crea + leggi/brucia), Pulizia amicizia
                assert (
                    await client.post(f"/social/friends/request/{temp_uid}", headers=admin_hdrs)
                ).status_code in (200, 201)
                assert (
                    await client.post(f"/social/friends/accept/{fap.id}", headers=hdrs)
                ).status_code in (200, 201)
                r_nt = await client.post(
                    "/interactions",
                    headers=admin_hdrs,
                    json={
                        "interaction_type": "EPHEMERAL_MSG",
                        "recipient_id": temp_uid,
                        "content": "Notifica test CRUD v15.9.18",
                    },
                )
                assert r_nt.status_code in (200, 201), r_nt.text
                nt_id = r_nt.json()["id"]
                r_nt_read = await client.get(f"/interactions/{nt_id}", headers=hdrs)
                assert r_nt_read.status_code == 200 and r_nt_read.json()["read_at"] is not None
                assert (await client.delete(f"/social/friends/{fap.id}", headers=hdrs)).status_code in (
                    200,
                    204,
                )

                # 7) PROFILO + CAMBIO PASSWORD (ordinario + obbligatorio) + DISATTIVAZIONE
                r_prof = await client.patch(
                    "/users/me/settings",
                    headers=hdrs,
                    json={
                        "default_startup_page": "/shopping",
                        "module_preferences": {"cinema": True},
                        "streaming_providers": [{"provider_id": 8, "provider_name": "Netflix"}],
                    },
                )
                assert r_prof.status_code == 200, r_prof.text
                assert r_prof.json()["default_startup_page"] == "/shopping"

                r_pw1 = await client.patch(
                    "/users/me/settings",
                    headers=hdrs,
                    json={
                        "current_password": "Password1!",
                        "new_password": "Password2!",
                        "confirm_new_password": "Password2!",
                    },
                )
                assert r_pw1.status_code == 200, r_pw1.text
                assert (
                    await client.post(
                        "/auth/login", data={"username": _TEMP_USERNAME, "password": "Password1!"}
                    )
                ).status_code == 401
                assert (
                    await client.post(
                        "/auth/login", data={"username": _TEMP_USERNAME, "password": "Password2!"}
                    )
                ).status_code == 200

                r_rst = await client.post(
                    f"/admin/users/{temp_uid}/reset-password",
                    headers=admin_hdrs,
                    json={"new_password": "TempPassword3!", "must_change_password": True},
                )
                assert r_rst.status_code == 200
                r_log_req = await client.post(
                    "/auth/login", data={"username": _TEMP_USERNAME, "password": "TempPassword3!"}
                )
                assert r_log_req.status_code == 200 and r_log_req.json()["access_scope"] == "password_change"
                pw_hdrs = {"Authorization": f"Bearer {r_log_req.json()['access_token']}"}
                r_cpr = await client.post(
                    "/auth/change-password-required",
                    headers=pw_hdrs,
                    json={"current_password": "TempPassword3!", "new_password": "FinalPassword4!"},
                )
                assert r_cpr.status_code == 200 and r_cpr.json()["access_scope"] == "app"
                final_hdrs = {"Authorization": f"Bearer {r_cpr.json()['access_token']}"}
                assert (await client.delete("/users/me", headers=final_hdrs)).status_code == 200

        asyncio.run(_scenario())
        assert core_db.engine.pool.checkedout() == 0
    finally:
        cleanup_crud_test_user_and_entities()
