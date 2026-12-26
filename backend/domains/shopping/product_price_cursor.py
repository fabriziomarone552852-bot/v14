"""
Helper di paginazione a cursore cifrato Fernet e struttura di accumulo per Brand
usati da `product_price_detail_service.py` (`v15.9.17`, `SHOPPING-004`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional, Tuple

from backend.domains.shopping.batch_crypto import decrypt_batch_cursor, encrypt_batch_cursor
from backend.domains.shopping.unit_normalization import RawPriceObservation

BRAND_PREVIEW_LIMIT = 10
UNBRANDED_KEY = "unbranded"
UNBRANDED_LABEL = "Senza marca"


@dataclass
class BrandInsightsAccumulator:
    norm_key: str
    brand_key: str
    brand_id: Optional[int]
    brand_name: str
    is_unbranded: bool
    brand_notes: Optional[str] = None
    brand_sentiment: Optional[str] = None
    brand_comment: Optional[str] = None
    rows: list = field(default_factory=list)
    observations: List[RawPriceObservation] = field(default_factory=list)
    personal_count: int = 0


def encode_product_insights_cursor(
    viewer_user_id: int,
    product_id: int,
    scope: str,
    brand_key: Optional[str],
    eff_date: date,
    acc_rank: int,
    batch_id: int,
) -> str:
    return encrypt_batch_cursor(
        viewer_user_id,
        False,
        {
            "t": "pi2",
            "p": int(product_id),
            "sc": scope,
            "b": brand_key or "",
            "d": eff_date.isoformat(),
            "a": int(acc_rank),
            "i": int(batch_id),
        },
    )


def decode_product_insights_cursor(
    viewer_user_id: int,
    product_id: int,
    scope: str,
    brand_key: Optional[str],
    cursor: str,
) -> Optional[Tuple[date, int, int]]:
    data = decrypt_batch_cursor(viewer_user_id, False, cursor)
    if data is None:
        return None
    if data.get("t") != "pi2" or str(data.get("sc", "")) != scope:
        return None
    if data.get("p") != int(product_id) or str(data.get("b", "")) != (brand_key or ""):
        return None
    try:
        return (
            date.fromisoformat(str(data["d"])),
            int(str(data.get("a", 0))),
            int(str(data["i"])),
        )
    except (KeyError, ValueError, TypeError):
        return None


def slice_product_rows_with_cursor(
    rows: list,
    *,
    viewer_user_id: int,
    product_id: int,
    scope: str,
    brand_key: Optional[str],
    cursor: Optional[str],
    limit: int,
) -> Tuple[list, bool, Optional[str], bool]:
    filtered = rows
    cursor_reset = False
    if cursor:
        decoded = decode_product_insights_cursor(
            viewer_user_id, product_id, scope, brand_key, cursor
        )
        if decoded is None:
            cursor_reset = True
        else:
            c_date, c_acc, c_id = decoded
            filtered = [
                r
                for r in rows
                if (r[7], int(r[8]), int(r[0])) < (c_date, c_acc, c_id)
            ]

    has_more = len(filtered) > limit
    page_rows = filtered[:limit]
    next_cursor: Optional[str] = None
    if has_more and page_rows:
        last_r = page_rows[-1]
        next_cursor = encode_product_insights_cursor(
            viewer_user_id,
            product_id,
            scope,
            brand_key,
            last_r[7],
            int(last_r[8]),
            int(last_r[0]),
        )
    return page_rows, has_more, next_cursor, cursor_reset
