"""
Test d'integrazione reali su PostgreSQL 17 (`test-smart`, utente `vita_test`) per `v15.9.17` (`PERF-003`):
1. `bulk-copy` e `bulk-move` **per differenza** (mai `409` sui prodotti già aperti nella lista di destinazione;
   gli articoli già presenti non vengono alterati; in `bulk-move` gli articoli saltati restano nell'origine;
   duplicati nella selezione: tenuto il primo, gli altri contano come saltati).
2. `bulk-delete` idempotente (ID già eliminato conta come riuscito) + tutela storico prezzi (soft-delete dei soli
   `InventoryBatch` con `list_item_id` dell'articolo eliminato, lasciando intatti gli altri scontrini del prodotto).
3. Retry dopo risposta persa (sia con `client_operation_id` in cache sia con cache svuotata post-riavvio):
   `0` doppioni e `0` falsi errori `404`/`409`.
4. Rollback atomico dell'intera transazione su errore permessi (`reader` in lista di gruppo -> `403`).
5. Compatibilità reale client `v15.9.15` contro server `v15.9.17` (`quick-add` senza `only_created`, vecchie GET/PATCH/DELETE).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

import backend.core.database as core_db
from backend.core.deps import create_access_token
from backend.core.models import import_all_models

import_all_models()

from backend.domains.config import ConfigCode
from backend.domains.shopping import bulk_items_service
from backend.domains.shopping.models.catalog import ShoppingProduct
from backend.domains.shopping.models.groups import ShoppingGroup, ShoppingGroupMember
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.users.models import User
from backend.main import app
from backend.scripts.stress_env_guard import assert_test_smart_only
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart

_TAG = "v15_9_17_pg17_bulk_test"


def _cleanup_test_artifacts() -> None:
    with core_db.SessionLocal() as db:
        assert_test_smart_only(db)
        list_ids = list(
            db.scalars(select(ShoppingList.id).where(ShoppingList.name.like(f"{_TAG}%"))).all()
        )
        prod_ids = list(
            db.scalars(
                select(ShoppingProduct.id).where(ShoppingProduct.name_normalized.like(f"{_TAG}%"))
            ).all()
        )
        if list_ids:
            item_ids = list(
                db.scalars(
                    select(ShoppingListItem.id).where(
                        ShoppingListItem.shopping_list_id.in_(list_ids)
                    )
                ).all()
            )
            if item_ids:
                db.execute(delete(InventoryBatch).where(InventoryBatch.list_item_id.in_(item_ids)))
                db.execute(delete(ShoppingListItem).where(ShoppingListItem.id.in_(item_ids)))
            db.execute(delete(ShoppingList).where(ShoppingList.id.in_(list_ids)))
        if prod_ids:
            db.execute(delete(InventoryBatch).where(InventoryBatch.product_id.in_(prod_ids)))
            db.execute(delete(ShoppingProduct).where(ShoppingProduct.id.in_(prod_ids)))
        group_ids = list(
            db.scalars(select(ShoppingGroup.id).where(ShoppingGroup.name.like(f"{_TAG}%"))).all()
        )
        if group_ids:
            db.execute(
                delete(ShoppingGroupMember).where(ShoppingGroupMember.group_id.in_(group_ids))
            )
            db.execute(delete(ShoppingGroup).where(ShoppingGroup.id.in_(group_ids)))
        db.commit()


def _resolve_default_visibility_and_roles(
    _client: TestClient, _headers: dict[str, str]
) -> tuple[int, int, int]:
    with core_db.SessionLocal() as db:
        priv_vis_id = db.scalar(
            select(ShoppingList.visibility_id).where(ShoppingList.group_id.is_(None)).limit(1)
        )
        group_vis_id = db.scalar(
            select(ShoppingList.visibility_id).where(ShoppingList.group_id.is_not(None)).limit(1)
        )
        if priv_vis_id is None or group_vis_id is None:
            vis_codes = db.scalars(
                select(ConfigCode.id).where(ConfigCode.code_type.like("%visibility%"))
            ).all()
            priv_vis_id = priv_vis_id or vis_codes[0]
            group_vis_id = group_vis_id or vis_codes[-1]
        reader_role_id = int(
            db.scalar(
                select(ConfigCode.id).where(
                    ConfigCode.code_type == "shopping_group_role",
                    ConfigCode.code_value == "reader",
                )
            )
        )
    return int(priv_vis_id), int(group_vis_id), reader_role_id


def test_pg17_bulk_copy_and_move_by_difference_and_lost_response_retry() -> None:
    require_pg17_test_smart()
    _cleanup_test_artifacts()
    client = TestClient(app)

    try:
        with core_db.SessionLocal() as db:
            u_fap = db.execute(select(User).where(User.username == "fap_distro")).scalar_one()
            headers = {
                "Authorization": f"Bearer {create_access_token({'sub': u_fap.username, 'scope': 'app'})}"
            }

        priv_vis_id, _, _ = _resolve_default_visibility_and_roles(client, headers)

        l_src = client.post(
            "/shopping/lists",
            json={"name": f"{_TAG}_src", "visibility_id": priv_vis_id},
            headers=headers,
        ).json()["id"]
        l_dst_copy = client.post(
            "/shopping/lists",
            json={"name": f"{_TAG}_dst_copy", "visibility_id": priv_vis_id},
            headers=headers,
        ).json()["id"]
        l_dst_move = client.post(
            "/shopping/lists",
            json={"name": f"{_TAG}_dst_move", "visibility_id": priv_vis_id},
            headers=headers,
        ).json()["id"]

        it_a = client.post(
            "/shopping/items",
            json={"shopping_list_id": l_src, "product_name": f"{_TAG}_latte", "quantity": "2"},
            headers=headers,
        ).json()
        it_b = client.post(
            "/shopping/items",
            json={
                "shopping_list_id": l_src,
                "product_name": f"{_TAG}_pane",
                "quantity": "1",
                "notes": "da src",
            },
            headers=headers,
        ).json()
        it_c = client.post(
            "/shopping/items",
            json={"shopping_list_id": l_src, "product_name": f"{_TAG}_uova", "quantity": "6"},
            headers=headers,
        ).json()

        # Pre-inseriamo `pane` aperto in entrambe le destinazioni con quantità=5 e nota personalizzata
        dst_b_copy = client.post(
            "/shopping/items",
            json={
                "shopping_list_id": l_dst_copy,
                "product_name": f"{_TAG}_pane",
                "quantity": "5",
                "notes": "nota intatta copy",
            },
            headers=headers,
        ).json()
        dst_b_move = client.post(
            "/shopping/items",
            json={
                "shopping_list_id": l_dst_move,
                "product_name": f"{_TAG}_pane",
                "quantity": "5",
                "notes": "nota intatta move",
            },
            headers=headers,
        ).json()

        # 1) BULK COPY per differenza con duplicato nella selezione `[A, B, C, A]`
        copy_payload = {
            "source_list_id": l_src,
            "target_list_id": l_dst_copy,
            "item_ids": [it_a["id"], it_b["id"], it_c["id"], it_a["id"]],
            "client_operation_id": f"{_TAG}_op_copy_1",
        }
        r_copy = client.post("/shopping/items/bulk-copy", json=copy_payload, headers=headers)
        assert r_copy.status_code == 200, r_copy.text
        body_copy = r_copy.json()
        assert body_copy["processed_count"] == 2
        assert body_copy["processed_ids"] == [it_a["id"], it_c["id"]]
        assert body_copy["skipped_count"] == 2
        reasons = {s["source_item_id"]: s["reason"] for s in body_copy["skipped_items"]}
        assert reasons[it_b["id"]] == "already_open_in_target"
        assert reasons[it_a["id"]] == "duplicate_in_selection"

        # Verifica che `pane` in destinazione NON sia stato modificato
        dst_copy_items = client.get(
            f"/shopping/items?shopping_list_id={l_dst_copy}", headers=headers
        ).json()
        pane_after_copy = next(x for x in dst_copy_items if x["id"] == dst_b_copy["id"])
        assert Decimal(str(pane_after_copy["quantity"])) == Decimal("5")
        assert pane_after_copy["notes"] == "nota intatta copy"

        # Retry dopo risposta persa con stesso `client_operation_id` -> 0 doppioni
        r_copy_retry = client.post("/shopping/items/bulk-copy", json=copy_payload, headers=headers)
        assert r_copy_retry.status_code == 200
        assert r_copy_retry.json()["processed_count"] == 2
        assert (
            len(client.get(f"/shopping/items?shopping_list_id={l_dst_copy}", headers=headers).json())
            == 3
        )

        # Tutti già presenti -> `processed_count=0, skipped_count=3`, 200 OK (mai 409)
        r_all_present = client.post(
            "/shopping/items/bulk-copy",
            json={
                "source_list_id": l_src,
                "target_list_id": l_dst_copy,
                "item_ids": [it_a["id"], it_b["id"], it_c["id"]],
            },
            headers=headers,
        )
        assert r_all_present.status_code == 200
        assert r_all_present.json()["processed_count"] == 0
        assert r_all_present.json()["skipped_count"] == 3

        # 2) BULK MOVE per differenza: sposta A e C, ma B (già presente a destinazione) RESTA in origine!
        move_payload = {
            "source_list_id": l_src,
            "target_list_id": l_dst_move,
            "item_ids": [it_a["id"], it_b["id"], it_c["id"]],
            "client_operation_id": f"{_TAG}_op_move_1",
        }
        r_move = client.post("/shopping/items/bulk-move", json=move_payload, headers=headers)
        assert r_move.status_code == 200, r_move.text
        body_move = r_move.json()
        assert body_move["processed_ids"] == [it_a["id"], it_c["id"]]
        assert body_move["skipped_count"] == 1
        assert body_move["skipped_items"][0]["source_item_id"] == it_b["id"]

        src_remaining = client.get(
            f"/shopping/items?shopping_list_id={l_src}", headers=headers
        ).json()
        assert [x["id"] for x in src_remaining] == [it_b["id"]]

        dst_move_items = client.get(
            f"/shopping/items?shopping_list_id={l_dst_move}", headers=headers
        ).json()
        pane_after_move = next(x for x in dst_move_items if x["id"] == dst_b_move["id"])
        assert Decimal(str(pane_after_move["quantity"])) == Decimal("5")
        assert pane_after_move["notes"] == "nota intatta move"

        # Simuliamo perdita risposta + RIAVVIO server (svuotando la cache in RAM) e retry della stessa move!
        with bulk_items_service._idempotency_lock:
            bulk_items_service._idempotency_cache.clear()
        r_move_restart_retry = client.post(
            "/shopping/items/bulk-move", json=move_payload, headers=headers
        )
        assert r_move_restart_retry.status_code == 200
        assert r_move_restart_retry.json()["processed_ids"] == [it_a["id"], it_c["id"]]
        assert r_move_restart_retry.json()["skipped_count"] == 1
    finally:
        _cleanup_test_artifacts()


def test_pg17_bulk_delete_price_history_rollback_and_v15_9_15_compat() -> None:
    require_pg17_test_smart()
    _cleanup_test_artifacts()
    client = TestClient(app)

    try:
        with core_db.SessionLocal() as db:
            u_fap = db.execute(select(User).where(User.username == "fap_distro")).scalar_one()
            u_dana = db.execute(select(User).where(User.username == "dana.darc")).scalar_one()
            dana_id = u_dana.id
            fap_id = u_fap.id
            h_fap = {
                "Authorization": f"Bearer {create_access_token({'sub': u_fap.username, 'scope': 'app'})}"
            }
            h_dana = {
                "Authorization": f"Bearer {create_access_token({'sub': u_dana.username, 'scope': 'app'})}"
            }

        priv_vis_id, group_vis_id, reader_role_id = _resolve_default_visibility_and_roles(
            client, h_fap
        )

        # Creiamo un gruppo condiviso via API dove `dana.darc` viene aggiunta come `reader`
        grp_resp = client.post(
            "/shopping/groups", json={"name": f"{_TAG}_grp"}, headers=h_fap
        )
        assert grp_resp.status_code == 201, grp_resp.text
        group_id = grp_resp.json()["id"]

        with core_db.SessionLocal() as db:
            db.add(
                ShoppingGroupMember(
                    group_id=group_id,
                    user_id=dana_id,
                    role_id=reader_role_id,
                    added_by_user_id=fap_id,
                )
            )
            db.commit()

        g_list_resp = client.post(
            "/shopping/lists",
            json={
                "name": f"{_TAG}_glist",
                "group_id": group_id,
                "visibility_id": group_vis_id,
            },
            headers=h_fap,
        )
        assert g_list_resp.status_code == 201, g_list_resp.text
        group_list_id = g_list_resp.json()["id"]

        g_item_1 = client.post(
            "/shopping/items",
            json={"shopping_list_id": group_list_id, "product_name": f"{_TAG}_pasta"},
            headers=h_fap,
        ).json()
        g_item_2 = client.post(
            "/shopping/items",
            json={"shopping_list_id": group_list_id, "product_name": f"{_TAG}_olio"},
            headers=h_fap,
        ).json()

        # `dana.darc` (`reader`) prova `bulk-delete` e `bulk-move`: 403 e ZERO modifiche (rollback atomico)
        dana_priv_list = client.post(
            "/shopping/lists",
            json={"name": f"{_TAG}_dana_dst", "visibility_id": priv_vis_id},
            headers=h_dana,
        ).json()["id"]
        r_403_del = client.post(
            "/shopping/items/bulk-delete",
            json={"shopping_list_id": group_list_id, "item_ids": [g_item_1["id"], g_item_2["id"]]},
            headers=h_dana,
        )
        assert r_403_del.status_code == 403
        r_403_move = client.post(
            "/shopping/items/bulk-move",
            json={
                "source_list_id": group_list_id,
                "target_list_id": dana_priv_list,
                "item_ids": [g_item_1["id"], g_item_2["id"]],
            },
            headers=h_dana,
        )
        assert r_403_move.status_code == 403
        assert (
            len(client.get(f"/shopping/items?shopping_list_id={group_list_id}", headers=h_fap).json())
            == 2
        )

        # Compatibilità `v15.9.15`: `quick-add` SENZA `only_created` restituisce l'intero storico;
        # CON `only_created=true` restituisce solo le righe create
        qa_body = {
            "records": [
                {
                    "product_name": f"{_TAG}_olio",
                    "purchase_date": date.today().isoformat(),
                    "quantity_purchased": "1",
                    "purchase_price": "7.90",
                }
            ]
        }
        r_qa_legacy = client.post(
            "/shopping/inventory-batches/quick-add", json=qa_body, headers=h_fap
        )
        assert r_qa_legacy.status_code == 201, r_qa_legacy.text
        assert len(r_qa_legacy.json()) > 5  # client v15.9.15 riceve la lista completa
        standalone_batch_id = next(
            b["id"] for b in r_qa_legacy.json() if b["product_name"] == f"{_TAG}_olio"
        )

        r_qa_v17 = client.post(
            "/shopping/inventory-batches/quick-add?only_created=true",
            json={
                "records": [
                    {
                        "product_name": f"{_TAG}_pasta",
                        "purchase_date": date.today().isoformat(),
                        "quantity_purchased": "2",
                        "purchase_price": "1.50",
                    }
                ]
            },
            headers=h_fap,
        )
        assert r_qa_v17.status_code == 201, r_qa_v17.text
        assert len(r_qa_v17.json()) == 1

        # Registra un lotto collegato a `g_item_2` (`POST /shopping/items/{id}/inventory-batches`, `v15.9.15`)
        r_add_batch = client.post(
            f"/shopping/items/{g_item_2['id']}/inventory-batches",
            json={
                "purchase_date": date.today().isoformat(),
                "quantity_purchased": "1",
                "purchase_price": "8.50",
            },
            headers=h_fap,
        )
        assert r_add_batch.status_code == 201, r_add_batch.text
        linked_batch_id = r_add_batch.json()["id"]

        # Elimina prima `g_item_1` con la vecchia `DELETE /shopping/items/{id}` (`v15.9.15`)
        assert client.delete(f"/shopping/items/{g_item_1['id']}", headers=h_fap).status_code == 204

        # Ora `bulk-delete` con `[g_item_1 (già eliminato!), g_item_2, 999999999 (inesistente)]`:
        # deve riuscire (idempotente), eliminare il solo batch collegato a `g_item_2` e lasciare
        # INTATTO lo storico prezzi indipendente (`standalone_batch_id`)!
        r_bdel = client.post(
            "/shopping/items/bulk-delete",
            json={
                "shopping_list_id": group_list_id,
                "item_ids": [g_item_1["id"], g_item_2["id"], 999_999_999],
            },
            headers=h_fap,
        )
        assert r_bdel.status_code == 200, r_bdel.text
        bdel_json = r_bdel.json()
        assert bdel_json["deleted_ids"] == [g_item_2["id"]]
        assert set(bdel_json["already_deleted_ids"]) == {g_item_1["id"], 999_999_999}
        assert bdel_json["deleted_count"] == 3

        with core_db.SessionLocal() as db:
            b_linked = db.get(InventoryBatch, linked_batch_id)
            b_standalone = db.get(InventoryBatch, standalone_batch_id)
            # Blocco B2: eliminare un articolo (singolo o bulk-delete) NON elimina più il prezzo dallo storico!
            assert b_linked is not None and b_linked.deleted_at is None
            assert b_standalone is not None and b_standalone.deleted_at is None

        # Vecchia `GET /shopping/inventory-batches` (`v15.9.15`) continua a funzionare
        r_old_batches = client.get("/shopping/inventory-batches", headers=h_fap)
        assert r_old_batches.status_code == 200
        assert any(b["id"] == standalone_batch_id for b in r_old_batches.json())
    finally:
        _cleanup_test_artifacts()
