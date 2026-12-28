"""
Controllo accessi in scrittura/eliminazione su `InventoryBatch` e serializzatori anonimizzati
per gli endpoint legacy e di dettaglio articolo/community (`v15.9.17`, Blocco B2).

Garanzie:
- Un utente non può mai modificare o eliminare gli acquisti altrui (`403 Forbidden`).
- Gli acquisti altrui espongono solo prodotto, marca, negozio, prezzo, quantità, unità, offerta e `YYYY-MM`,
  con ID negativo opaco e zero campi privati (`notes`, `list_name`, `shopping_list_id`, `list_item_id`, user IDs).
- Gli acquisti propri e quelli delle liste condivise attive di cui l'utente fa parte restano completi.
"""
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import and_, case, or_, select
from sqlalchemy.orm import Session

from backend.domains.shopping import repository as repo
from backend.domains.shopping.batches_query_core import (
    build_pool_batches_core,
    compute_row_can_manage,
    format_batch_date,
    load_product_brand_lookup,
    month_floor_sql,
    opaque_anon_batch_id,
    resolve_fallback_brand,
)
from backend.domains.shopping.models.catalog import ShoppingProduct
from backend.domains.shopping.models.groups import ShoppingGroup
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.users.models import User


def is_batch_accessible_outside_admin(
    db: Session,
    db_batch: InventoryBatch,
    current_user: User,
) -> bool:
    """Ritorna True solo se l'utente ha già diritto di accesso a questo acquisto fuori dall'Admin."""
    if (
        db_batch.created_by_user_id == current_user.id
        or db_batch.purchased_by_user_id == current_user.id
    ):
        return True

    if db_batch.list_item_id:
        raw_item = (
            db.query(ShoppingListItem)
            .filter(ShoppingListItem.id == db_batch.list_item_id)
            .first()
        )
        if raw_item and raw_item.shopping_list_id:
            acc_list = repo.get_list_accessible(db, raw_item.shopping_list_id, current_user.id)
            if acc_list:
                return True
    return False


def assert_admin_batch_privacy_mutation_allowed(
    db: Session,
    db_batch: InventoryBatch,
    current_user: User,
    update_data: dict,
    *,
    admin_view: bool = False,
) -> None:
    """In vista Admin impedisce di modificare note personali o cambiare proprietario/lista di acquisti altrui."""
    if not admin_view:
        return
    if is_batch_accessible_outside_admin(db, db_batch, current_user):
        return

    if "notes" in update_data:
        raise HTTPException(
            status_code=403,
            detail="Non puoi modificare le note personali di acquisti altrui.",
        )
    if (
        "purchased_by_user_id" in update_data
        and update_data["purchased_by_user_id"] != db_batch.purchased_by_user_id
    ):
        raise HTTPException(
            status_code=403,
            detail="Non puoi cambiare il proprietario di un acquisto altrui.",
        )
    if "shopping_list_id" in update_data:
        current_item = repo.get_item(db, db_batch.list_item_id) if db_batch.list_item_id else None
        current_list_id = current_item.shopping_list_id if current_item else None
        if update_data["shopping_list_id"] != current_list_id:
            raise HTTPException(
                status_code=403,
                detail="Non puoi spostare un acquisto altrui su un'altra lista.",
            )


def assert_can_manage_batch(
    db: Session,
    db_batch: InventoryBatch,
    current_user: User,
    *,
    action_verb: str = "modificare",
    admin_view: bool = False,
) -> None:
    """Verifica rigorosa dei permessi di modifica/eliminazione di un `InventoryBatch` (`admin_view` solo in Admin)."""
    if admin_view:
        if not current_user.is_superuser:
            raise HTTPException(
                status_code=403,
                detail="Accesso riservato agli amministratori.",
            )
        return

    is_own = (
        db_batch.created_by_user_id == current_user.id
        or db_batch.purchased_by_user_id == current_user.id
    )
    if is_own:
        return

    if db_batch.list_item_id:
        raw_item = (
            db.query(ShoppingListItem)
            .filter(ShoppingListItem.id == db_batch.list_item_id)
            .first()
        )
        if raw_item and raw_item.shopping_list_id:
            acc_list = repo.get_list_accessible(db, raw_item.shopping_list_id, current_user.id)
            if acc_list:
                if acc_list.group_id:
                    role = repo.get_user_role_code_in_group(db, acc_list.group_id, current_user.id)
                    if role == "reader":
                        raise HTTPException(
                            status_code=403,
                            detail=f"I lettori non hanno i permessi per {action_verb} i rilevamenti di prezzo nel gruppo.",
                        )
                    if role in ("owner", "admin", "editor"):
                        return
                elif acc_list.owner_id == current_user.id:
                    return

    raise HTTPException(
        status_code=403,
        detail=f"Non hai i permessi per {action_verb} questo rilevamento di prezzo.",
    )


def _matching_product_ids(db: Session, product_id: Optional[int], fallback_name: Optional[str] = None) -> List[int]:
    target_name: Optional[str] = None
    if product_id:
        target_name = db.scalar(select(ShoppingProduct.name_normalized).where(ShoppingProduct.id == product_id))
    elif fallback_name:
        target_name = fallback_name
    if target_name:
        ids = [
            int(pid)
            for (pid,) in db.execute(
                select(ShoppingProduct.id).where(
                    ShoppingProduct.name_normalized == target_name,
                    ShoppingProduct.deleted_at.is_(None),
                )
            ).all()
        ]
        if ids:
            return ids
    return [int(product_id)] if product_id else []


def _query_and_serialize_item_batches(
    db: Session,
    current_user: User,
    extra_filter,
    *,
    force_full_access: bool = False,
    accessible_only: bool = False,
    own_or_item_id: Optional[int] = None,
    prioritize_item_id: Optional[int] = None,
) -> List[dict]:
    core = build_pool_batches_core(db, current_user.id)
    eff_date = (
        InventoryBatch.purchase_date
        if (force_full_access or accessible_only or own_or_item_id is not None)
        else case(
            (core.is_accessible_expr.is_(True), InventoryBatch.purchase_date),
            else_=month_floor_sql(db, InventoryBatch.purchase_date),
        )
    )
    acc_rank = case((core.is_accessible_expr.is_(True), 1), else_=0)
    where_clauses = [core.pool_cond, extra_filter]
    if own_or_item_id is not None:
        where_clauses.append(
            or_(
                core.is_own_expr.is_(True),
                and_(
                    InventoryBatch.list_item_id == int(own_or_item_id),
                    core.is_accessible_expr.is_(True),
                ),
            )
        )
    elif accessible_only:
        where_clauses.append(core.is_accessible_expr.is_(True))

    order_clauses = []
    if prioritize_item_id is not None:
        order_clauses.append(case((InventoryBatch.list_item_id == int(prioritize_item_id), 1), else_=0).desc())
    order_clauses.extend([eff_date.desc(), acc_rank.desc(), InventoryBatch.id.desc()])

    rows = db.execute(
        core.base_from.with_only_columns(
            InventoryBatch.id,
            InventoryBatch.product_id,
            ShoppingProduct.name_normalized,
            ShoppingListItem.name_normalized,
            InventoryBatch.brand_id,
            core.br_direct.name_normalized,
            InventoryBatch.purchase_date,
            InventoryBatch.quantity_purchased,
            InventoryBatch.purchase_price,
            InventoryBatch.supplier_id,
            core.sup.name_normalized,
            ShoppingListItem.unit_id,
            core.unit_cfg.code_value,
            core.unit_cfg.code_name,
            ShoppingListItem.shopping_list_id,
            ShoppingList.name,
            ShoppingList.deleted_at,
            ShoppingList.owner_id,
            ShoppingGroup.id,
            ShoppingGroup.owner_id,
            core.role_cfg.code_value,
            InventoryBatch.list_item_id,
            ShoppingListItem.deleted_at,
            InventoryBatch.created_by_user_id,
            InventoryBatch.purchased_by_user_id,
            ShoppingListItem.notes,
            InventoryBatch.is_on_sale,
            core.is_own_expr,
            core.is_accessible_expr,
        )
        .where(*where_clauses)
        .order_by(*order_clauses)
    ).all()

    if not rows:
        return []
    pb_map = load_product_brand_lookup(db)

    out: List[dict] = []
    for r in rows:
        bid_val, pid_val, prod_norm, item_norm = int(r[0]), r[1], r[2], r[3]
        direct_bid, direct_bname, p_date, qty, p_price = r[4], r[5], r[6], r[7], r[8]
        u_price = (p_price / qty).quantize(Decimal("0.01")) if qty else None
        resolved_bid, resolved_bname = (
            (direct_bid, direct_bname)
            if direct_bid is not None
            else resolve_fallback_brand(pb_map, pid_val, item_norm)
        )
        unit_name = (r[12] or r[13]) if (r[12] or r[13]) else None
        is_own = bool(r[27])
        is_acc = True if force_full_access else bool(r[28])
        can_manage = compute_row_can_manage(
            batch_id=bid_val,
            viewer_id=current_user.id,
            viewer_is_superuser=bool(current_user.is_superuser),
            admin_view=force_full_access,
            is_own=is_own,
            is_accessible=is_acc,
            list_owner_id=r[17],
            group_id=r[18],
            group_owner_id=r[19],
            group_role_code=r[20],
        )

        if is_acc:
            list_active = r[16] is None
            item_active = r[22] is None
            out.append(
                {
                    "id": bid_val,
                    "product_id": pid_val,
                    "product_name": prod_norm or item_norm or "Prodotto",
                    "brand_id": resolved_bid,
                    "brand_name": resolved_bname,
                    "purchase_date": format_batch_date(p_date, True),
                    "quantity_purchased": qty,
                    "purchase_price": p_price,
                    "unit_price": u_price,
                    "supplier_id": r[9],
                    "supplier_name": r[10],
                    "unit_id": r[11],
                    "unit_name": unit_name,
                    "shopping_list_id": r[14] if list_active else None,
                    "list_name": r[15],
                    "list_item_id": r[21] if item_active else None,
                    "created_by_user_id": r[23],
                    "purchased_by_user_id": r[24],
                    "is_seed": bool(bid_val <= 41),
                    "is_own": is_own,
                    "is_accessible": is_acc,
                    "can_manage": can_manage,
                    "notes": r[25],
                    "is_on_sale": bool(r[26]),
                }
            )
        else:
            out.append(
                {
                    "id": opaque_anon_batch_id(current_user.id, bid_val),
                    "product_id": pid_val,
                    "product_name": prod_norm or "Prodotto",
                    "brand_id": resolved_bid,
                    "brand_name": resolved_bname,
                    "purchase_date": format_batch_date(p_date, False),
                    "quantity_purchased": qty,
                    "purchase_price": p_price,
                    "unit_price": u_price,
                    "supplier_id": r[9],
                    "supplier_name": r[10],
                    "unit_id": r[11],
                    "unit_name": unit_name,
                    "shopping_list_id": None,
                    "list_name": None,
                    "list_item_id": None,
                    "created_by_user_id": None,
                    "purchased_by_user_id": None,
                    "is_seed": None,
                    "is_own": False,
                    "is_accessible": False,
                    "can_manage": False,
                    "notes": None,
                    "is_on_sale": bool(r[26]),
                }
            )
    return out


def serialize_created_own_batches(
    db: Session,
    current_user: User,
    batch_ids: List[int],
) -> List[dict]:
    if not batch_ids:
        return []
    return _query_and_serialize_item_batches(
        db,
        current_user,
        InventoryBatch.id.in_(batch_ids),
        force_full_access=True,
    )


def list_item_batches_anonymized(
    db: Session,
    current_user: User,
    item_id: int,
) -> List[dict]:
    """
    Storico acquisti personali/condivisi (`id > 0`) per un articolo di lista accessibile dell'utente
    (tab "Miei acquisti" + `useShoppingItemsPurchase` in `v15.9.15` e `v15.9.17`; il pool comune resta
    servito da `/products/{id}/community-prices`, `/products/{id}/inventory-batches`, `/paged`, ecc.).
    """
    target_item = repo.get_item_accessible(db, item_id, current_user.id)
    if not target_item:
        raise HTTPException(status_code=404, detail="Articolo non trovato o non accessibile")

    prod_ids = _matching_product_ids(db, target_item.product_id, target_item.name_normalized)
    cond = (
        or_(InventoryBatch.product_id.in_(prod_ids), InventoryBatch.list_item_id == item_id)
        if prod_ids
        else (InventoryBatch.list_item_id == item_id)
    )
    return _query_and_serialize_item_batches(
        db,
        current_user,
        cond,
        own_or_item_id=item_id,
        prioritize_item_id=item_id,
    )


def list_community_prices_anonymized(
    db: Session,
    current_user: Optional[User],
    product_id: int,
    limit: int = 50,
) -> List[dict]:
    """Prezzi del pool comune per un prodotto (`YYYY-MM` per gli acquisti altrui, `YYYY-MM-DD` per i propri/condivisi)."""
    if not repo.get_product(db, product_id):
        return []
    prod_ids = _matching_product_ids(db, product_id)
    viewer_id = current_user.id if current_user is not None else None
    core = build_pool_batches_core(db, viewer_id)
    eff_date = case(
        (core.is_accessible_expr.is_(True), InventoryBatch.purchase_date),
        else_=month_floor_sql(db, InventoryBatch.purchase_date),
    )
    acc_rank = case((core.is_accessible_expr.is_(True), 1), else_=0)

    rows = db.execute(
        core.base_from.with_only_columns(
            InventoryBatch.product_id,
            ShoppingListItem.name_normalized,
            InventoryBatch.brand_id,
            core.br_direct.name_normalized,
            InventoryBatch.purchase_date,
            InventoryBatch.quantity_purchased,
            InventoryBatch.purchase_price,
            InventoryBatch.supplier_id,
            core.sup.name_normalized,
            core.unit_cfg.code_value,
            core.unit_cfg.code_name,
            InventoryBatch.is_on_sale,
            core.is_accessible_expr,
        )
        .where(
            core.pool_cond,
            InventoryBatch.product_id.in_(prod_ids),
            InventoryBatch.purchase_price > 0,
        )
        .order_by(eff_date.desc(), acc_rank.desc(), InventoryBatch.id.desc())
        .limit(limit)
    ).all()

    if not rows:
        return []
    pb_map = load_product_brand_lookup(db)

    out: List[dict] = []
    for r in rows:
        pid_val, item_norm, direct_bid, direct_bname = r[0], r[1], r[2], r[3]
        p_date, qty, p_price = r[4], r[5], r[6]
        u_price = (p_price / qty).quantize(Decimal("0.01")) if qty else p_price
        resolved_bid, resolved_bname = (
            (direct_bid, direct_bname)
            if direct_bid is not None
            else resolve_fallback_brand(pb_map, pid_val, item_norm)
        )
        unit_name = (r[9] or r[10]) if (r[9] or r[10]) else None
        out.append(
            {
                "purchase_date": format_batch_date(p_date, bool(r[12])),
                "unit_price": u_price,
                "supplier_id": r[7],
                "supplier_name": r[8],
                "brand_id": resolved_bid,
                "brand_name": resolved_bname,
                "unit_name": unit_name,
                "is_on_sale": bool(r[11]),
            }
        )
    return out
