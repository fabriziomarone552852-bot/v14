"""
Nucleo SQL condiviso (`O(1)`, zero idratazione ORM) per la visibilità `1:1` di `inventory_batch`,
la risoluzione storica dei brand e la data odierna in `Europe/Rome` (`v15.9.17`, `PERF-003`).
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, aliased

from backend.domains.config import ConfigCode
from backend.domains.shopping.models.catalog import (
    ShoppingProduct,
    ShoppingProductBrand,
    ShoppingSupplier,
)
from backend.domains.shopping.models.groups import ShoppingGroup, ShoppingGroupMember
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.users.models import User

ROME_TZ = ZoneInfo("Europe/Rome")


def today_in_rome() -> date:
    """Data odierna calcolata esplicitamente nel fuso orario `Europe/Rome`."""
    return datetime.now(ROME_TZ).date()


def get_admin_ids(db: Session) -> List[int]:
    ids = [
        uid
        for (uid,) in db.query(User.id)
        .filter(User.is_superuser.is_(True), User.deleted_at.is_(None))
        .all()
    ]
    if 1 not in ids:
        ids.append(1)
    return ids


def load_product_brand_lookup(db: Session) -> Dict[int, List[Tuple[int, str]]]:
    """Carica in 1 query leggera la mappa `{product_id: [(brand_id, brand_name_normalized), ...]}`."""
    rows = (
        db.query(
            ShoppingProductBrand.product_id,
            ShoppingSupplier.id,
            ShoppingSupplier.name_normalized,
        )
        .join(ShoppingSupplier, ShoppingSupplier.id == ShoppingProductBrand.brand_id)
        .filter(ShoppingSupplier.deleted_at.is_(None))
        .order_by(ShoppingProductBrand.id.asc())
        .all()
    )
    out: Dict[int, List[Tuple[int, str]]] = {}
    for pid, bid, bname in rows:
        out.setdefault(int(pid), []).append((int(bid), str(bname)))
    return out


def resolve_fallback_brand(
    pb_map: Dict[int, List[Tuple[int, str]]],
    product_id: Optional[int],
    item_name: Optional[str],
) -> Tuple[Optional[int], Optional[str]]:
    if not product_id:
        return None, None
    links = pb_map.get(product_id)
    if not links:
        return None, None
    if item_name and "(" in item_name and ")" in item_name:
        cand = item_name.split("(")[-1].split(")")[0].strip().lower()
        for bid, bname in links:
            if bname.lower() == cand:
                return bid, bname
    if len(links) == 1:
        return links[0]
    return None, None


def build_visible_batches_core(db: Session, user_id: int):
    """
    Costruisce le entità aliased e il predicato di visibilità `1:1` identico a `list_all_batches_for_user`,
    con filtro diretto `ShoppingGroupMember.user_id == user_id` nel `LEFT OUTER JOIN` per impedire
    qualsiasi moltiplicazione di righe nei gruppi condivisi (`ux_shopping_group_members_group_user`).
    """
    admin_ids = get_admin_ids(db)
    sup = aliased(ShoppingSupplier, name="sup")
    br_direct = aliased(ShoppingSupplier, name="br_direct")
    sole_br = aliased(ShoppingSupplier, name="sole_br")

    sole_pb_sq = (
        select(
            ShoppingProductBrand.product_id.label("pid"),
            func.max(ShoppingProductBrand.brand_id).label("sole_brand_id"),
        )
        .join(
            ShoppingSupplier,
            and_(
                ShoppingSupplier.id == ShoppingProductBrand.brand_id,
                ShoppingSupplier.deleted_at.is_(None),
            ),
        )
        .group_by(ShoppingProductBrand.product_id)
        .having(func.count(ShoppingProductBrand.id) == 1)
        .subquery("sole_pb")
    )

    base_from = (
        select(InventoryBatch.id)
        .outerjoin(
            ShoppingProduct,
            and_(
                ShoppingProduct.id == InventoryBatch.product_id,
                ShoppingProduct.deleted_at.is_(None),
            ),
        )
        .outerjoin(
            sup,
            and_(sup.id == InventoryBatch.supplier_id, sup.deleted_at.is_(None)),
        )
        .outerjoin(
            br_direct,
            and_(br_direct.id == InventoryBatch.brand_id, br_direct.deleted_at.is_(None)),
        )
        .outerjoin(sole_pb_sq, sole_pb_sq.c.pid == InventoryBatch.product_id)
        .outerjoin(
            sole_br,
            and_(sole_br.id == sole_pb_sq.c.sole_brand_id, sole_br.deleted_at.is_(None)),
        )
        .outerjoin(ShoppingListItem, ShoppingListItem.id == InventoryBatch.list_item_id)
        .outerjoin(ConfigCode, ConfigCode.id == ShoppingListItem.unit_id)
        .outerjoin(ShoppingList, ShoppingList.id == ShoppingListItem.shopping_list_id)
        .outerjoin(
            ShoppingGroup,
            and_(
                ShoppingGroup.id == ShoppingList.group_id,
                ShoppingGroup.deleted_at.is_(None),
            ),
        )
        .outerjoin(
            ShoppingGroupMember,
            and_(
                ShoppingGroupMember.group_id == ShoppingGroup.id,
                ShoppingGroupMember.user_id == user_id,
                ShoppingGroupMember.removed_at.is_(None),
            ),
        )
    )

    visibility_cond = and_(
        InventoryBatch.deleted_at.is_(None),
        or_(
            InventoryBatch.list_item_id.is_(None),
            InventoryBatch.list_item_id == 0,
            ShoppingListItem.id.is_(None),
            and_(ShoppingListItem.deleted_at.is_(None), ShoppingList.deleted_at.is_(None)),
        ),
        or_(
            InventoryBatch.id <= 41,
            InventoryBatch.created_by_user_id == user_id,
            InventoryBatch.purchased_by_user_id == user_id,
            InventoryBatch.created_by_user_id.in_(admin_ids),
            InventoryBatch.purchased_by_user_id.in_(admin_ids),
            and_(
                InventoryBatch.list_item_id.is_not(None),
                or_(
                    ShoppingList.owner_id == user_id,
                    ShoppingGroup.owner_id == user_id,
                    ShoppingGroupMember.user_id == user_id,
                ),
            ),
        ),
    )

    return base_from, visibility_cond, sup, br_direct, sole_br


def fetch_visible_batch_tuples(db: Session, user_id: int):
    """Restituisce le sole tuple leggere visibili all'utente ordinate per `(purchase_date DESC, created_at DESC, id DESC)`."""
    base_from, vis_cond, sup, br_direct, _ = build_visible_batches_core(db, user_id)
    return db.execute(
        base_from.with_only_columns(
            InventoryBatch.id,
            InventoryBatch.product_id,
            ShoppingProduct.name_normalized,
            ShoppingListItem.name_normalized,
            InventoryBatch.brand_id,
            br_direct.name_normalized,
            InventoryBatch.purchase_date,
            InventoryBatch.quantity_purchased,
            InventoryBatch.purchase_price,
            InventoryBatch.supplier_id,
            sup.name_normalized,
            ConfigCode.code_value,
            ConfigCode.code_name,
        )
        .where(vis_cond)
        .order_by(
            InventoryBatch.purchase_date.desc(),
            InventoryBatch.created_at.desc(),
            InventoryBatch.id.desc(),
        )
    ).all()
