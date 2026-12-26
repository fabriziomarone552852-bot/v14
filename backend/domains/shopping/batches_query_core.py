"""
Nucleo SQL condiviso (`O(1)`, zero idratazione ORM) per il pool comune dei prezzi `inventory_batch`,
l'anonimizzazione server-side degli acquisti altrui (`YYYY-MM` + ID opachi + cursori cifrati) e la
risoluzione storica di brand/unità anche dopo l'eliminazione dell'articolo di lista (`v15.9.17`, Blocco B2).
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import hmac
import json
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Boolean, Date, and_, case, cast, func, literal, or_, select, type_coerce
from sqlalchemy.orm import Session, aliased
from sqlalchemy.sql.elements import ColumnElement

from backend.core.settings import get_settings
from backend.domains.config import ConfigCode
from backend.domains.shopping.models.catalog import (
    ShoppingProduct,
    ShoppingProductBrand,
    ShoppingSupplier,
)
from backend.domains.shopping.models.groups import ShoppingGroup, ShoppingGroupMember
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem

ROME_TZ = ZoneInfo("Europe/Rome")


def today_in_rome() -> date:
    """Data odierna calcolata esplicitamente nel fuso orario `Europe/Rome`."""
    return datetime.now(ROME_TZ).date()


def month_floor_date(d: date) -> date:
    """Tronca una data al primo giorno del mese (`YYYY-MM-01`) per granularità mensile."""
    return date(d.year, d.month, 1)


def format_batch_date(d: date, full_access: bool) -> str:
    """Formatta la data come `YYYY-MM-DD` per acquisti propri/condivisi o `YYYY-MM` per acquisti altrui."""
    return d.isoformat() if full_access else f"{d.year:04d}-{d.month:02d}"


def _secret_bytes() -> bytes:
    return get_settings().secret_key.get_secret_value().encode("utf-8")


def opaque_anon_batch_id(viewer_user_id: int, batch_id: int) -> int:
    """
    Genera un ID intero negativo opaco (`< 0`), deterministico per `(viewer_user_id, batch_id)`,
    non invertibile, non monotono e non correlabile tra utenti diversi.
    Essendo `< 0` (`<= 41`), anche i client `v15.9.15` nascondono automaticamente Modifica/Elimina.
    """
    digest = hmac.new(
        _secret_bytes(),
        f"anon-shopping-batch:v1:{int(viewer_user_id)}:{int(batch_id)}".encode("utf-8"),
        hashlib.sha256,
    ).digest()
    val = int.from_bytes(digest[:4], "big") % 2_000_000_000
    return -(1 + val)


def _cursor_fernet(viewer_user_id: int, admin_view: bool) -> Fernet:
    scope = "admin" if admin_view else "pool"
    key_material = hashlib.sha256(
        _secret_bytes() + f":shopping-paged-cursor:{scope}:{int(viewer_user_id)}".encode("utf-8")
    ).digest()
    return Fernet(base64.urlsafe_b64encode(key_material))


def encrypt_batch_cursor(viewer_user_id: int, admin_view: bool, payload: Dict[str, object]) -> str:
    """Cifra il cursore keyset con Fernet per non esporre mai `batch.id` o date grezze in base64."""
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return _cursor_fernet(viewer_user_id, admin_view).encrypt(raw).decode("ascii")


def decrypt_batch_cursor(viewer_user_id: int, admin_view: bool, token: str) -> Dict[str, object]:
    """Decifra e valida il cursore keyset vincolato all'utente e alla modalità (`pool` vs `admin`)."""
    try:
        raw = _cursor_fernet(viewer_user_id, admin_view).decrypt(token.encode("ascii"))
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("Payload cursore non valido")
        return parsed
    except (InvalidToken, ValueError, TypeError) as exc:
        raise ValueError("Cursore non valido o scaduto") from exc


def month_floor_sql(db: Session, col: ColumnElement[date]) -> ColumnElement[date]:
    """Espressione SQL `DATE` troncata al 1° del mese (compatibile PostgreSQL 17 e SQLite)."""
    dialect = db.bind.dialect.name if db.bind is not None else "postgresql"
    if dialect == "sqlite":
        return type_coerce(func.date(col, "start of month"), Date)
    return cast(func.date_trunc("month", col), Date)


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


@dataclass(frozen=True)
class PoolBatchesCore:
    base_from: object
    pool_cond: ColumnElement[bool]
    is_buyer_expr: ColumnElement[bool]
    is_own_expr: ColumnElement[bool]
    is_shared_list_expr: ColumnElement[bool]
    is_accessible_expr: ColumnElement[bool]
    sup: object
    br_direct: object
    sole_br: object
    unit_cfg: object
    role_cfg: object


def build_pool_batches_core(db: Session, user_id: Optional[int]) -> PoolBatchesCore:
    """
    Costruisce le entità `LEFT OUTER JOIN` strettamente `1:1` per il pool comune dei prezzi:
    - Tutti i record `InventoryBatch.deleted_at IS NULL` restano nel pool anche quando l'eventuale
      `ShoppingListItem`, `ShoppingList` o `ShoppingGroup` collegato viene eliminato in seguito.
    - `ShoppingGroupMember` filtra `user_id == viewer` direttamente nella condizione di `OUTER JOIN`,
      impedendo qualsiasi moltiplicazione di righe nei gruppi condivisi (`0` doppi conteggi).
    """
    viewer_id = int(user_id) if user_id is not None else -1
    sup = aliased(ShoppingSupplier, name="sup")
    br_direct = aliased(ShoppingSupplier, name="br_direct")
    sole_br = aliased(ShoppingSupplier, name="sole_br")
    unit_cfg = aliased(ConfigCode, name="unit_cfg")
    role_cfg = aliased(ConfigCode, name="role_cfg")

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
        .outerjoin(sup, and_(sup.id == InventoryBatch.supplier_id, sup.deleted_at.is_(None)))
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
        .outerjoin(unit_cfg, unit_cfg.id == ShoppingListItem.unit_id)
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
                ShoppingGroupMember.user_id == viewer_id,
                ShoppingGroupMember.removed_at.is_(None),
            ),
        )
        .outerjoin(role_cfg, role_cfg.id == ShoppingGroupMember.role_id)
    )

    pool_cond = InventoryBatch.deleted_at.is_(None)

    if user_id is None:
        false_expr: ColumnElement[bool] = literal(False, type_=Boolean)
        return PoolBatchesCore(
            base_from=base_from,
            pool_cond=pool_cond,
            is_buyer_expr=false_expr,
            is_own_expr=false_expr,
            is_shared_list_expr=false_expr,
            is_accessible_expr=false_expr,
            sup=sup,
            br_direct=br_direct,
            sole_br=sole_br,
            unit_cfg=unit_cfg,
            role_cfg=role_cfg,
        )

    is_buyer_expr = case(
        (
            InventoryBatch.purchased_by_user_id.is_not(None),
            InventoryBatch.purchased_by_user_id == viewer_id,
        ),
        else_=(InventoryBatch.created_by_user_id == viewer_id),
    )
    is_own_expr = or_(
        InventoryBatch.purchased_by_user_id == viewer_id,
        InventoryBatch.created_by_user_id == viewer_id,
    )
    is_shared_list_expr = and_(
        InventoryBatch.list_item_id.is_not(None),
        ShoppingList.id.is_not(None),
        ShoppingList.deleted_at.is_(None),
        or_(
            ShoppingList.owner_id == viewer_id,
            and_(
                ShoppingGroup.id.is_not(None),
                or_(
                    ShoppingGroup.owner_id == viewer_id,
                    ShoppingGroupMember.user_id == viewer_id,
                ),
            ),
        ),
    )
    is_accessible_expr = case(
        (or_(is_own_expr, is_shared_list_expr), True),
        else_=False,
    )

    return PoolBatchesCore(
        base_from=base_from,
        pool_cond=pool_cond,
        is_buyer_expr=case((is_buyer_expr, True), else_=False),
        is_own_expr=case((is_own_expr, True), else_=False),
        is_shared_list_expr=case((is_shared_list_expr, True), else_=False),
        is_accessible_expr=is_accessible_expr,
        sup=sup,
        br_direct=br_direct,
        sole_br=sole_br,
        unit_cfg=unit_cfg,
        role_cfg=role_cfg,
    )


def compute_row_can_manage(
    *,
    batch_id: int,
    viewer_id: int,
    viewer_is_superuser: bool,
    admin_view: bool,
    is_own: bool,
    is_accessible: bool,
    list_owner_id: Optional[int],
    group_id: Optional[int],
    group_owner_id: Optional[int],
    group_role_code: Optional[str],
) -> bool:
    """Determina se l'utente può modificare/eliminare la rilevazione nella vista corrente."""
    if admin_view and viewer_is_superuser:
        return True
    if not is_accessible:
        return False
    if batch_id <= 41:
        return viewer_is_superuser
    if is_own:
        return True
    if list_owner_id == viewer_id:
        return True
    if group_id is not None:
        if group_owner_id == viewer_id:
            return True
        return group_role_code in ("owner", "admin", "editor")
    return False


def fetch_pool_batch_tuples(db: Session, user_id: Optional[int]):
    """
    Restituisce in 1 query leggera le tuple del pool comune ordinate per
    `(eff_date DESC, is_accessible DESC, id DESC)` senza esporre l'ordine giornaliero altrui.
    """
    core = build_pool_batches_core(db, user_id)
    eff_date = case(
        (core.is_accessible_expr.is_(True), InventoryBatch.purchase_date),
        else_=month_floor_sql(db, InventoryBatch.purchase_date),
    )
    acc_rank = case((core.is_accessible_expr.is_(True), 1), else_=0)
    return db.execute(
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
            core.unit_cfg.code_value,
            core.unit_cfg.code_name,
            core.is_accessible_expr,
            core.is_buyer_expr,
        )
        .where(core.pool_cond)
        .order_by(eff_date.desc(), acc_rank.desc(), InventoryBatch.id.desc())
    ).all()
