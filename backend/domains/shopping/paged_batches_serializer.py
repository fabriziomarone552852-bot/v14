"""
Helper di cifratura cursore keyset e serializzazione righe (`admin_view` / propri vs anonimi `altrui`)
per `paged_batches_service.py` (`v15.9.17`, Blocco B2).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional, Tuple

from backend.domains.shopping.batches_query_core import (
    compute_row_can_manage,
    decrypt_batch_cursor,
    encrypt_batch_cursor,
    format_batch_date,
    opaque_anon_batch_id,
    resolve_fallback_brand,
)
from backend.domains.shopping.schemas.bulk_and_paged import (
    BatchSortField,
    PagedBatchItemResponse,
    SortOrder,
)
from backend.domains.users.models import User


def encode_paged_batch_cursor(
    viewer_user_id: int,
    admin_view: bool,
    sort_by: BatchSortField,
    sort_order: SortOrder,
    sort_val: object,
    eff_date: date,
    acc_rank: int,
    batch_id: int,
) -> str:
    payload: dict[str, object] = {
        "s": sort_by,
        "o": sort_order,
        "v": str(sort_val) if sort_val is not None else "",
        "d": eff_date.isoformat(),
        "a": int(acc_rank),
        "i": int(batch_id),
    }
    return encrypt_batch_cursor(viewer_user_id, admin_view, payload)


def decode_paged_batch_cursor(
    viewer_user_id: int,
    admin_view: bool,
    cursor: str,
    expected_sort_by: BatchSortField,
    expected_sort_order: SortOrder,
) -> Optional[Tuple[str, date, int, int]]:
    """
    Decifra e valida il cursore keyset; se il cursore non è più valido (chiave ruotata, manomesso,
    altro utente, altro scope o ordinamento cambiato) restituisce `None` così il servizio riparte
    automaticamente dalla prima pagina (`200 OK`, `cursor_reset=True`) senza restituire errore.
    """
    data = decrypt_batch_cursor(viewer_user_id, admin_view, cursor)
    if data is None:
        return None
    if data.get("s") != expected_sort_by or data.get("o") != expected_sort_order:
        return None
    try:
        raw_v = str(data["v"])
        c_date = date.fromisoformat(str(data["d"]))
        c_acc = int(str(data.get("a", 0)))
        c_id = int(str(data["i"]))
        effective_sort = "purchaseDate" if (expected_sort_by == "id" and not admin_view) else expected_sort_by
        if effective_sort == "id":
            int(raw_v)
        elif effective_sort not in ("purchaseDate", "productName"):
            Decimal(raw_v)
        return (raw_v, c_date, c_acc, c_id)
    except (KeyError, ValueError, TypeError, InvalidOperation):
        return None


def serialize_paged_batch_rows(
    page_rows: list,
    pb_map: Dict[int, List[Tuple[int, str]]],
    current_user: User,
    admin_view: bool,
) -> List[PagedBatchItemResponse]:
    items: List[PagedBatchItemResponse] = []
    for r in page_rows:
        bid_val, pid_val, prod_norm, item_norm = int(r[0]), r[1], r[2], r[3]
        direct_bid, direct_bname, raw_p_date = r[4], r[5], r[6]
        qty, p_price = r[9], r[10]
        u_price = (p_price / qty).quantize(Decimal("0.01")) if qty else None
        resolved_bid, resolved_bname = (
            (direct_bid, direct_bname)
            if direct_bid is not None
            else resolve_fallback_brand(pb_map, pid_val, item_norm)
        )
        unit_name = (r[14] or r[15]) if (r[14] or r[15]) else None
        is_own = bool(r[29])
        is_acc = bool(r[30])
        full_access = admin_view or is_acc
        can_manage = compute_row_can_manage(
            batch_id=bid_val,
            viewer_id=current_user.id,
            viewer_is_superuser=bool(current_user.is_superuser),
            admin_view=admin_view,
            is_own=is_own,
            is_accessible=is_acc,
            list_owner_id=r[19],
            group_id=r[20],
            group_owner_id=r[21],
            group_role_code=r[22],
        )

        if full_access:
            list_active = r[18] is None
            item_active = r[24] is None
            raw_notes = r[27]
            mask_notes = bool(admin_view and not is_acc)
            display_notes = ("***" if raw_notes else None) if mask_notes else raw_notes
            items.append(
                PagedBatchItemResponse(
                    id=bid_val,
                    product_id=pid_val,
                    product_name=prod_norm or item_norm or "Prodotto",
                    brand_id=resolved_bid,
                    brand_name=resolved_bname,
                    purchase_date=format_batch_date(raw_p_date, True),
                    quantity_purchased=qty,
                    purchase_price=p_price,
                    unit_price=u_price,
                    supplier_id=r[11],
                    supplier_name=r[12],
                    unit_id=r[13],
                    unit_name=unit_name,
                    shopping_list_id=r[16] if list_active else None,
                    list_name=r[17],
                    list_item_id=r[23] if item_active else None,
                    created_by_user_id=r[25],
                    purchased_by_user_id=r[26],
                    is_seed=bool(bid_val <= 41),
                    is_own=is_own,
                    is_accessible=is_acc,
                    can_manage=can_manage,
                    notes=display_notes,
                    is_notes_masked=mask_notes,
                    is_on_sale=bool(r[28]),
                )
            )
        else:
            items.append(
                PagedBatchItemResponse(
                    id=opaque_anon_batch_id(current_user.id, bid_val),
                    product_id=pid_val,
                    product_name=prod_norm or "Prodotto",
                    brand_id=resolved_bid,
                    brand_name=resolved_bname,
                    purchase_date=format_batch_date(raw_p_date, False),
                    quantity_purchased=qty,
                    purchase_price=p_price,
                    unit_price=u_price,
                    supplier_id=r[11],
                    supplier_name=r[12],
                    unit_id=r[13],
                    unit_name=unit_name,
                    shopping_list_id=None,
                    list_name=None,
                    list_item_id=None,
                    created_by_user_id=None,
                    purchased_by_user_id=None,
                    is_seed=None,
                    is_own=False,
                    is_accessible=False,
                    can_manage=False,
                    notes=None,
                    is_notes_masked=False,
                    is_on_sale=bool(r[28]),
                )
            )
    return items
