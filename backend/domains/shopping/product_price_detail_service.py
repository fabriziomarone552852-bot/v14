"""
Servizio `O(1)` per il dettaglio prezzi di un singolo prodotto (`v15.9.17`, `SHOPPING-004`):
- `GET /shopping/products/{product_id}/price-insights`
- Ricerca server-side su TUTTO lo storico del prodotto (marca e negozio su tutti i prezzi;
  lista e note SOLO sui propri acquisti / liste condivise accessibili).
- Statistiche server-side su tutto lo storico per prodotto e per ogni marca (`lowest_price` omogeneo
  con esclusione `0 €`, `avg_price`, `latest_price`, `batch_count`) + paginazione a cursore cifrato.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from backend.domains.shopping.batches_query_core import (
    build_pool_batches_core,
    format_batch_date,
    month_floor_sql,
    resolve_fallback_brand,
)
from backend.domains.shopping.brand_judgment_service import format_legacy_brand_notes
from backend.domains.shopping.models.catalog import (
    ShoppingProduct,
    ShoppingProductBrand,
    ShoppingSupplier,
    ShoppingUserBrandJudgment,
)
from backend.domains.shopping.models.groups import ShoppingGroup
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.shopping.paged_batches_serializer import serialize_paged_batch_rows
from backend.domains.shopping.product_price_cursor import (
    BRAND_PREVIEW_LIMIT,
    UNBRANDED_KEY,
    UNBRANDED_LABEL,
    BrandInsightsAccumulator,
    slice_product_rows_with_cursor,
)
from backend.domains.shopping.schemas.product_insights import (
    ProductBrandPriceGroupResponse,
    ProductChronologicalPageResponse,
    ProductPriceInsightsResponse,
    ProductPriceInsightsScope,
    ProductPriceOverallSummaryResponse,
)
from backend.domains.shopping.unit_normalization import (
    RawPriceObservation,
    compute_homogeneous_price_stats,
)
from backend.domains.users.models import User


def get_product_price_insights(
    db: Session,
    current_user: User,
    product_id: int,
    *,
    scope: ProductPriceInsightsScope = "personal",
    search: Optional[str] = None,
    brand_key: Optional[str] = None,
    cursor: Optional[str] = None,
    limit: int = 40,
) -> ProductPriceInsightsResponse:
    product_row = db.execute(
        select(ShoppingProduct.id, ShoppingProduct.name_normalized).where(
            ShoppingProduct.id == product_id,
            ShoppingProduct.deleted_at.is_(None),
        )
    ).first()
    if product_row is None:
        raise HTTPException(status_code=404, detail="Prodotto non trovato.")

    canonical_name = (product_row[1] or "").strip()
    matching_pids = [
        int(r[0])
        for r in db.execute(
            select(ShoppingProduct.id).where(
                ShoppingProduct.deleted_at.is_(None),
                func.lower(ShoppingProduct.name_normalized) == canonical_name.lower(),
            )
        ).all()
    ] or [int(product_id)]

    pb_rows = db.execute(
        select(
            ShoppingProductBrand.product_id,
            ShoppingSupplier.id,
            ShoppingSupplier.name_normalized,
        )
        .join(
            ShoppingSupplier,
            and_(
                ShoppingSupplier.id == ShoppingProductBrand.brand_id,
                ShoppingSupplier.deleted_at.is_(None),
            ),
        )
        .where(ShoppingProductBrand.product_id.in_(matching_pids))
        .order_by(ShoppingProductBrand.id.asc())
    ).all()

    user_judgment_rows = db.execute(
        select(
            ShoppingUserBrandJudgment.brand_id,
            ShoppingSupplier.name_normalized,
            ShoppingUserBrandJudgment.sentiment,
            ShoppingUserBrandJudgment.notes,
        )
        .join(
            ShoppingSupplier,
            and_(
                ShoppingSupplier.id == ShoppingUserBrandJudgment.brand_id,
                ShoppingSupplier.deleted_at.is_(None),
            ),
        )
        .where(
            ShoppingUserBrandJudgment.user_id == current_user.id,
            ShoppingUserBrandJudgment.product_id.in_(matching_pids),
        )
        .order_by(
            ShoppingUserBrandJudgment.updated_at.desc(),
            ShoppingUserBrandJudgment.id.desc(),
        )
    ).all()

    user_judgments_by_norm: Dict[str, Tuple[int, str, Optional[str], str, Optional[str]]] = {}
    for j_bid, j_bname, j_sent, j_notes in user_judgment_rows:
        j_clean = str(j_bname or "").strip()
        if not j_clean:
            continue
        norm_jb = j_clean.lower()
        if norm_jb not in user_judgments_by_norm:
            formatted = format_legacy_brand_notes(str(j_sent), j_notes)
            user_judgments_by_norm[norm_jb] = (
                int(j_bid),
                j_clean,
                formatted,
                str(j_sent),
                j_notes,
            )

    pb_map: Dict[int, List[Tuple[int, str]]] = {}
    catalog_brands_by_norm: Dict[
        str, Tuple[int, str, Optional[str], Optional[str], Optional[str]]
    ] = {}
    for pid_val, bid_val, bname_val in pb_rows:
        bname_clean = str(bname_val or "").strip()
        if not bname_clean:
            continue
        pb_map.setdefault(int(pid_val), []).append((int(bid_val), bname_clean))
        norm_b = bname_clean.lower()
        if norm_b not in catalog_brands_by_norm:
            uj = user_judgments_by_norm.get(norm_b)
            catalog_brands_by_norm[norm_b] = (
                int(bid_val),
                bname_clean,
                uj[2] if uj else None,
                uj[3] if uj else None,
                uj[4] if uj else None,
            )
    for norm_jb, (j_bid, j_bname, j_fmt, j_sent, j_notes) in user_judgments_by_norm.items():
        if norm_jb not in catalog_brands_by_norm:
            catalog_brands_by_norm[norm_jb] = (j_bid, j_bname, j_fmt, j_sent, j_notes)

    core = build_pool_batches_core(db, current_user.id)
    is_acc_expr = core.is_accessible_expr
    eff_date_expr = case(
        (is_acc_expr.is_(True), InventoryBatch.purchase_date),
        else_=month_floor_sql(db, InventoryBatch.purchase_date),
    )
    acc_rank_expr = case((is_acc_expr.is_(True), 1), else_=0)

    all_rows = db.execute(
        core.base_from.with_only_columns(
            InventoryBatch.id,
            InventoryBatch.product_id,
            ShoppingProduct.name_normalized,
            ShoppingListItem.name_normalized,
            InventoryBatch.brand_id,
            core.br_direct.name_normalized,
            InventoryBatch.purchase_date,
            eff_date_expr.label("eff_date"),
            acc_rank_expr.label("acc_rank"),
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
            is_acc_expr,
        )
        .where(core.pool_cond, InventoryBatch.product_id.in_(matching_pids))
        .order_by(eff_date_expr.desc(), acc_rank_expr.desc(), InventoryBatch.id.desc())
    ).all()

    community_unfiltered = len(all_rows)
    personal_unfiltered = sum(1 for r in all_rows if bool(r[29]))
    scoped_rows = [r for r in all_rows if bool(r[29])] if scope == "personal" else all_rows
    unfiltered_total = personal_unfiltered if scope == "personal" else community_unfiltered
    q = (search or "").strip().lower()

    matched_rows: list = []
    overall_obs: List[RawPriceObservation] = []
    overall_personal = 0
    brand_acc_by_norm: Dict[str, BrandInsightsAccumulator] = {}

    for norm_b, (cb_id, cb_name, cb_notes, cb_sent, cb_comment) in catalog_brands_by_norm.items():
        # In "Personale" includiamo anche le marche giudicate dall'utente corrente ma mai comprate;
        # in "Community" tutte quelle del catalogo, mostrando sempre solo il giudizio personale corrente.
        if scope == "personal" and not (cb_notes and cb_notes.strip()):
            continue
        if q and q not in norm_b:
            continue
        brand_acc_by_norm[norm_b] = BrandInsightsAccumulator(
            norm_key=norm_b,
            brand_key=f"brand:{cb_id}",
            brand_id=cb_id,
            brand_name=cb_name,
            is_unbranded=False,
            brand_notes=cb_notes,
            brand_sentiment=cb_sent,
            brand_comment=cb_comment,
        )

    for r in scoped_rows:
        bid_val, pid_val, item_norm = int(r[0]), r[1], r[3]
        direct_bid, direct_bname = r[4], r[5]
        raw_p_date, eff_d, acc_rk = r[6], r[7], int(r[8])
        qty, p_price, sup_name = r[9], r[10], r[12]
        unit_code, unit_name_raw = r[14], r[15]
        list_name_val, notes_val = r[17], r[27]
        is_own, is_acc = bool(r[29]), bool(r[30])

        resolved_bid, resolved_bname = (
            (int(direct_bid), str(direct_bname))
            if direct_bid is not None and direct_bname
            else resolve_fallback_brand(pb_map, pid_val, item_norm)
        )
        clean_bname = (resolved_bname or "").strip()

        if q:
            brand_match = q in clean_bname.lower() or (not clean_bname and q in UNBRANDED_LABEL.lower())
            store_match = q in (sup_name or "").lower()
            own_meta_match = is_acc and (
                q in (list_name_val or "").lower() or q in (notes_val or "").lower()
            )
            if not (brand_match or store_match or own_meta_match):
                continue

        matched_rows.append(r)
        if is_own:
            overall_personal += 1

        obs = RawPriceObservation(
            batch_id=bid_val,
            purchase_price=p_price,
            quantity_purchased=qty,
            raw_unit_code=unit_code,
            raw_unit_name=unit_name_raw,
            supplier_name=sup_name,
            formatted_date=format_batch_date(raw_p_date, is_acc),
            effective_date=eff_d,
            acc_rank=acc_rk,
            brand_name=clean_bname or None,
        )
        overall_obs.append(obs)

        if clean_bname:
            norm_b = clean_bname.lower()
            cb_entry = catalog_brands_by_norm.get(norm_b)
            eff_bid = resolved_bid or (cb_entry[0] if cb_entry else None)
            eff_notes = cb_entry[2] if cb_entry else None
            eff_sent = cb_entry[3] if cb_entry else None
            eff_comment = cb_entry[4] if cb_entry else None
            acc = brand_acc_by_norm.get(norm_b)
            if acc is None:
                acc = BrandInsightsAccumulator(
                    norm_key=norm_b,
                    brand_key=f"brand:{eff_bid}" if eff_bid is not None else f"name:{norm_b}",
                    brand_id=eff_bid,
                    brand_name=clean_bname,
                    is_unbranded=False,
                    brand_notes=eff_notes,
                    brand_sentiment=eff_sent,
                    brand_comment=eff_comment,
                )
                brand_acc_by_norm[norm_b] = acc
            elif acc.brand_id is None and eff_bid is not None:
                acc.brand_id = eff_bid
                acc.brand_key = f"brand:{eff_bid}"
        else:
            acc = brand_acc_by_norm.get(UNBRANDED_KEY)
            if acc is None:
                acc = BrandInsightsAccumulator(
                    norm_key=UNBRANDED_KEY,
                    brand_key=UNBRANDED_KEY,
                    brand_id=None,
                    brand_name=UNBRANDED_LABEL,
                    is_unbranded=True,
                    brand_notes=None,
                )
                brand_acc_by_norm[UNBRANDED_KEY] = acc

        acc.rows.append(r)
        acc.observations.append(obs)
        if is_own:
            acc.personal_count += 1

    brand_groups: List[ProductBrandPriceGroupResponse] = []
    target_brand_rows: Optional[list] = None
    clean_brand_filter = (brand_key or "").strip() or None

    for acc in brand_acc_by_norm.values():
        if clean_brand_filter and acc.brand_key == clean_brand_filter:
            target_brand_rows = acc.rows

        b_stats = compute_homogeneous_price_stats(acc.observations)
        preview_slice, b_has_more, b_next_cursor, _ = slice_product_rows_with_cursor(
            acc.rows,
            viewer_user_id=current_user.id,
            product_id=product_id,
            scope=scope,
            brand_key=acc.brand_key,
            cursor=None,
            limit=BRAND_PREVIEW_LIMIT,
        )
        brand_groups.append(
            ProductBrandPriceGroupResponse(
                brand_key=acc.brand_key,
                brand_id=acc.brand_id,
                brand_name=acc.brand_name,
                is_unbranded=acc.is_unbranded,
                brand_notes=acc.brand_notes,
                brand_sentiment=acc.brand_sentiment,
                brand_comment=acc.brand_comment,
                batch_count=len(acc.rows),
                valid_price_count=b_stats.valid_price_count,
                personal_batch_count=acc.personal_count,
                primary_unit=b_stats.primary_unit,
                has_mixed_units=b_stats.has_mixed_units,
                distinct_units=list(b_stats.distinct_units),
                lowest_price=b_stats.lowest_price,
                lowest_supplier=b_stats.lowest_supplier,
                lowest_date=b_stats.lowest_date,
                lowest_unit=b_stats.lowest_unit,
                avg_price=b_stats.avg_price,
                latest_price=b_stats.latest_price,
                latest_supplier=b_stats.latest_supplier,
                latest_date=b_stats.latest_date,
                latest_unit=b_stats.latest_unit,
                preview_batches=serialize_paged_batch_rows(preview_slice, pb_map, current_user, False),
                has_more_batches=b_has_more,
                next_cursor=b_next_cursor,
            )
        )

    brand_groups.sort(
        key=lambda g: (
            0 if g.batch_count > 0 else 1,
            1 if g.is_unbranded else 0,
            -g.batch_count,
            g.brand_name.lower(),
        )
    )

    overall_stats = compute_homogeneous_price_stats(overall_obs)
    named_brands_count = sum(1 for g in brand_groups if not g.is_unbranded)

    source_for_page = (
        (target_brand_rows if target_brand_rows is not None else [])
        if clean_brand_filter is not None
        else matched_rows
    )
    page_rows, has_more, next_cursor, cursor_reset = slice_product_rows_with_cursor(
        source_for_page,
        viewer_user_id=current_user.id,
        product_id=product_id,
        scope=scope,
        brand_key=clean_brand_filter,
        cursor=cursor,
        limit=limit,
    )

    return ProductPriceInsightsResponse(
        overall_summary=ProductPriceOverallSummaryResponse(
            product_id=int(product_row[0]),
            product_name=canonical_name,
            scope=scope,
            total_batches=len(matched_rows),
            unfiltered_total_batches=unfiltered_total,
            personal_unfiltered_batches=personal_unfiltered,
            community_unfiltered_batches=community_unfiltered,
            valid_price_count=overall_stats.valid_price_count,
            personal_batches=overall_personal,
            brands_count=named_brands_count,
            primary_unit=overall_stats.primary_unit,
            has_mixed_units=overall_stats.has_mixed_units,
            distinct_units=list(overall_stats.distinct_units),
            lowest_price=overall_stats.lowest_price,
            lowest_supplier=overall_stats.lowest_supplier,
            lowest_date=overall_stats.lowest_date,
            lowest_unit=overall_stats.lowest_unit,
            avg_price=overall_stats.avg_price,
            latest_price=overall_stats.latest_price,
            latest_supplier=overall_stats.latest_supplier,
            latest_date=overall_stats.latest_date,
            latest_brand_name=overall_stats.latest_brand_name,
            latest_unit=overall_stats.latest_unit,
        ),
        brands=brand_groups,
        chronological_page=ProductChronologicalPageResponse(
            items=serialize_paged_batch_rows(page_rows, pb_map, current_user, False),
            next_cursor=next_cursor,
            has_more=has_more,
            cursor_reset=cursor_reset,
        ),
    )
