"""
Guardie di concorrenza thread-safe per creazione al volo di Prodotti, Brand,
Fornitori e Articoli Spesa su thread paralleli (`v15.9.16`, `TECH-011`).

Tutti i lock usano `KeyedThreadLocks` con reference counting esatto:
nessun lock detenuto o atteso viene mai rimosso dal registro (`active_refs > 0`).
"""
from __future__ import annotations

from typing import Tuple

from backend.core.concurrency import KeyedThreadLocks

# Lock per nome normalizzato su shopping_suppliers (tabella priva di UNIQUE su name_normalized)
supplier_name_locks: KeyedThreadLocks[str] = KeyedThreadLocks()

# Lock per nome normalizzato su shopping_products (accoppiato a SAVEPOINT su uq_shopping_products_name_normalized)
product_name_locks: KeyedThreadLocks[str] = KeyedThreadLocks()

# Lock per coppia (product_id, brand_id) su shopping_product_brands
product_brand_locks: KeyedThreadLocks[Tuple[int, int]] = KeyedThreadLocks()

# Lock per coppia (shopping_list_id, name_normalized) su articoli aperti
open_list_item_locks: KeyedThreadLocks[Tuple[int, str]] = KeyedThreadLocks()
