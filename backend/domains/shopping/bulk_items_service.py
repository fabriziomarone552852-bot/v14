"""
Servizio per azioni multiple atomiche su articoli spesa (`v15.9.17`, `PERF-003`):
- `bulk_delete_items`: eliminazione atomica e idempotente (gli articoli già eliminati contano come riusciti;
  soft-delete dei soli `InventoryBatch` collegati a `list_item_id`, identico a `delete_item` singolo).
- `bulk_copy_items` / `bulk_move_items`: lavorano **per differenza** (mai `409` sui prodotti già aperti
  nella destinazione; i duplicati nella selezione tengono il primo; in `bulk-move` i saltati restano
  nella lista di origine; retry dopo risposta persa 100% idempotente).
"""
from __future__ import annotations

from collections import OrderedDict
from datetime import date, datetime, timezone
import threading
from typing import List, Literal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.domains.shopping import repository as repo
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.shopping.schemas.bulk_and_paged import (
    BulkSkippedItemResponse,
    ShoppingItemsBulkDeleteRequest,
    ShoppingItemsBulkDeleteResponse,
    ShoppingItemsBulkMoveOrCopyRequest,
    ShoppingItemsBulkMoveOrCopyResponse,
)
from backend.domains.users.models import User

_LIST_NOT_FOUND = "Lista non trovata o non accessibile"
_ITEM_NOT_FOUND = "Articolo non trovato o non accessibile"
_MAX_IDEMPOTENCY_ENTRIES = 512

_idempotency_lock = threading.Lock()
_idempotency_cache: OrderedDict[tuple[int, str, str], object] = OrderedDict()


def _get_cached_op(user_id: int, action: str, op_id: str | None) -> object | None:
    if not op_id:
        return None
    with _idempotency_lock:
        key = (user_id, action, op_id)
        if key in _idempotency_cache:
            _idempotency_cache.move_to_end(key)
            return _idempotency_cache[key]
    return None


def _store_cached_op(user_id: int, action: str, op_id: str | None, value: object) -> None:
    if not op_id:
        return
    with _idempotency_lock:
        key = (user_id, action, op_id)
        _idempotency_cache[key] = value
        _idempotency_cache.move_to_end(key)
        while len(_idempotency_cache) > _MAX_IDEMPOTENCY_ENTRIES:
            _idempotency_cache.popitem(last=False)


def _display_item_label(item: ShoppingListItem) -> str:
    return item.name_normalized or (
        item.product.name_normalized if item.product else "articolo"
    )


def _assert_can_delete_on_list(db: Session, db_list: ShoppingList, user_id: int) -> None:
    if db_list.group_id:
        role = repo.get_user_role_code_in_group(db, db_list.group_id, user_id)
        if role != "owner":
            raise HTTPException(
                status_code=403,
                detail="Solo il proprietario (owner) del gruppo spesa può eliminare gli articoli.",
            )


def bulk_delete_items(
    db: Session,
    current_user: User,
    payload: ShoppingItemsBulkDeleteRequest,
) -> ShoppingItemsBulkDeleteResponse:
    cached = _get_cached_op(current_user.id, "bulk-delete", payload.client_operation_id)
    if isinstance(cached, ShoppingItemsBulkDeleteResponse):
        return cached

    ordered_ids: List[int] = list(dict.fromkeys(payload.item_ids))
    checked_lists: dict[int, ShoppingList] = {}

    if payload.shopping_list_id is not None:
        base_list = repo.get_list_accessible(db, payload.shopping_list_id, current_user.id)
        if not base_list:
            raise HTTPException(status_code=404, detail=_LIST_NOT_FOUND)
        _assert_can_delete_on_list(db, base_list, current_user.id)
        checked_lists[base_list.id] = base_list

    rows = (
        db.query(ShoppingListItem)
        .filter(ShoppingListItem.id.in_(ordered_ids))
        .all()
    )
    rows_by_id = {r.id: r for r in rows}

    to_delete: List[ShoppingListItem] = []
    already_deleted_ids: List[int] = []

    for iid in ordered_ids:
        row = rows_by_id.get(iid)
        if row is None:
            already_deleted_ids.append(iid)
            continue

        if row.shopping_list_id not in checked_lists:
            acc_list = repo.get_list_accessible(db, row.shopping_list_id, current_user.id)
            if not acc_list:
                raise HTTPException(status_code=404, detail=_ITEM_NOT_FOUND)
            _assert_can_delete_on_list(db, acc_list, current_user.id)
            checked_lists[acc_list.id] = acc_list

        if row.deleted_at is not None:
            already_deleted_ids.append(iid)
        else:
            to_delete.append(row)

    deleted_ids = [r.id for r in to_delete]
    if deleted_ids:
        now_dt = datetime.now(timezone.utc)
        today_dt = date.today()
        active_batches = (
            db.query(InventoryBatch)
            .filter(
                InventoryBatch.list_item_id.in_(deleted_ids),
                InventoryBatch.deleted_at.is_(None),
            )
            .all()
        )
        for batch in active_batches:
            batch.deleted_at = today_dt
            batch.deleted_by_user_id = current_user.id
            batch.updated_at = today_dt
            batch.updated_by_user_id = current_user.id

        for item in to_delete:
            item.deleted_at = now_dt
            item.updated_at = now_dt
            item.updated_by_user_id = current_user.id

        db.commit()

    response = ShoppingItemsBulkDeleteResponse(
        deleted_ids=deleted_ids,
        already_deleted_ids=already_deleted_ids,
        deleted_count=len(deleted_ids) + len(already_deleted_ids),
    )
    _store_cached_op(current_user.id, "bulk-delete", payload.client_operation_id, response)
    return response


def _load_source_items_verified(
    db: Session,
    user_id: int,
    item_ids: List[int],
    action: Literal["move", "copy"],
) -> dict[int, ShoppingListItem]:
    unique_ids = list(dict.fromkeys(item_ids))
    items = (
        db.query(ShoppingListItem)
        .options(*repo._item_loaders(), *repo._soft_delete_criteria())
        .filter(
            ShoppingListItem.id.in_(unique_ids),
            ShoppingListItem.deleted_at.is_(None),
        )
        .all()
    )
    items_by_id = {it.id: it for it in items}
    checked_lists: dict[int, tuple[ShoppingList, str | None]] = {}

    for uid in unique_ids:
        it = items_by_id.get(uid)
        if it is None:
            raise HTTPException(status_code=404, detail=_ITEM_NOT_FOUND)
        if it.shopping_list_id not in checked_lists:
            acc = repo.get_list_accessible(db, it.shopping_list_id, user_id)
            if not acc:
                raise HTTPException(status_code=404, detail=_ITEM_NOT_FOUND)
            role = (
                repo.get_user_role_code_in_group(db, acc.group_id, user_id)
                if acc.group_id
                else "owner"
            )
            checked_lists[it.shopping_list_id] = (acc, role)

        if action == "move":
            src_list, src_role = checked_lists[it.shopping_list_id]
            if src_list.is_completed:
                raise HTTPException(
                    status_code=400,
                    detail="Impossibile spostare articoli da una lista chiusa.",
                )
            if src_list.group_id:
                if src_role == "reader":
                    raise HTTPException(
                        status_code=403,
                        detail="I lettori non hanno i permessi per spostare gli articoli.",
                    )
                if it.is_purchased and src_role != "owner":
                    raise HTTPException(
                        status_code=403,
                        detail="Gli articoli già acquistati possono essere spostati solo dal proprietario del gruppo.",
                    )
    return items_by_id


def bulk_move_or_copy_items(
    db: Session,
    current_user: User,
    payload: ShoppingItemsBulkMoveOrCopyRequest,
    action: Literal["move", "copy"],
) -> ShoppingItemsBulkMoveOrCopyResponse:
    op_key = f"bulk-{action}"
    cached = _get_cached_op(current_user.id, op_key, payload.client_operation_id)
    if isinstance(cached, ShoppingItemsBulkMoveOrCopyResponse):
        return cached

    target_list = repo.get_list_accessible(db, payload.target_list_id, current_user.id)
    if not target_list:
        raise HTTPException(
            status_code=404,
            detail="Lista di destinazione non trovata o non accessibile.",
        )
    if target_list.is_completed:
        raise HTTPException(
            status_code=400,
            detail="La lista di destinazione è chiusa.",
        )

    if target_list.group_id:
        target_role = repo.get_user_role_code_in_group(db, target_list.group_id, current_user.id)
        if action == "copy" and target_role in ("reader", "editor"):
            raise HTTPException(
                status_code=403,
                detail="Gli editor e i lettori non hanno i permessi per inserire nuovi articoli.",
            )
        if action == "move" and target_role == "reader":
            raise HTTPException(
                status_code=403,
                detail="Non hai i permessi per spostare articoli in questa lista di gruppo.",
            )

    items_by_id = _load_source_items_verified(db, current_user.id, payload.item_ids, action)

    # Articoli già aperti nella lista di destinazione (escludendo, in caso di retry di move,
    # gli articoli della richiesta stessa che risultano già spostati a destinazione).
    retry_moved_ids = (
        {
            it.id
            for it in items_by_id.values()
            if payload.source_list_id is not None
            and payload.source_list_id != target_list.id
            and it.shopping_list_id == target_list.id
        }
        if action == "move"
        else set()
    )

    existing_open_rows = (
        db.query(ShoppingListItem.id, ShoppingListItem.name_normalized)
        .filter(
            ShoppingListItem.shopping_list_id == target_list.id,
            ShoppingListItem.deleted_at.is_(None),
            ShoppingListItem.is_purchased.is_(False),
        )
        .all()
    )
    open_names_in_target: set[str] = {
        norm for row_id, norm in existing_open_rows if row_id not in retry_moved_ids
    }

    seen_ids: set[int] = set()
    seen_names: set[str] = set()
    processed_source_ids: List[int] = []
    result_entity_ids: List[int] = []
    skipped_items: List[BulkSkippedItemResponse] = []
    now_dt = datetime.now(timezone.utc)

    for raw_id in payload.item_ids:
        src = items_by_id[raw_id]
        norm = src.name_normalized
        label = _display_item_label(src)

        if raw_id in seen_ids or norm in seen_names:
            skipped_items.append(
                BulkSkippedItemResponse(
                    source_item_id=raw_id,
                    product_name=label,
                    name_normalized=norm,
                    reason="duplicate_in_selection",
                )
            )
            continue

        seen_ids.add(raw_id)
        if norm in open_names_in_target:
            skipped_items.append(
                BulkSkippedItemResponse(
                    source_item_id=raw_id,
                    product_name=label,
                    name_normalized=norm,
                    reason="already_open_in_target",
                )
            )
            continue

        seen_names.add(norm)
        processed_source_ids.append(raw_id)

        if action == "copy":
            open_names_in_target.add(norm)
            cloned = ShoppingListItem(
                shopping_list_id=target_list.id,
                product_id=src.product_id,
                name_normalized=norm,
                quantity=src.quantity,
                unit_id=src.unit_id,
                notes=src.notes,
                is_purchased=False,
                created_at=now_dt,
                updated_at=now_dt,
                created_by_user_id=current_user.id,
                updated_by_user_id=current_user.id,
            )
            db.add(cloned)
            db.flush()
            result_entity_ids.append(cloned.id)
        else:
            if not src.is_purchased:
                open_names_in_target.add(norm)
            if src.shopping_list_id != target_list.id:
                src.shopping_list_id = target_list.id
                src.updated_at = now_dt
                src.updated_by_user_id = current_user.id
            result_entity_ids.append(src.id)

    db.commit()

    loaded_results: List[ShoppingListItem] = []
    if result_entity_ids:
        fetched = (
            db.query(ShoppingListItem)
            .options(*repo._item_loaders(), *repo._soft_delete_criteria())
            .filter(ShoppingListItem.id.in_(result_entity_ids))
            .all()
        )
        by_eid = {it.id: it for it in fetched}
        loaded_results = [by_eid[eid] for eid in result_entity_ids if eid in by_eid]

    response = ShoppingItemsBulkMoveOrCopyResponse(
        action=action,
        target_list_id=target_list.id,
        processed_items=loaded_results,
        processed_ids=processed_source_ids,
        skipped_items=skipped_items,
        processed_count=len(processed_source_ids),
        skipped_count=len(skipped_items),
    )
    _store_cached_op(current_user.id, op_key, payload.client_operation_id, response)
    return response
