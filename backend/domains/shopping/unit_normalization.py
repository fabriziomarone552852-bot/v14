"""
Normalizzazione omogenea di quantità, unità di misura, confezioni e prezzi a `0 €`
per il calcolo di `"Miglior prezzo"`, `"Prezzo medio"` e `"Ultimo prezzo"` (`v15.9.17`, `SHOPPING-004`).

Regole applicate:
1. Prezzi `<= 0 €` (omaggi, sconti 100%, prezzi mancanti) o quantità `<= 0`:
   restano visibili nell'elenco storico e contano in `batch_count`, ma sono SEMPRE esclusi
   da `lowest_price`, `avg_price` e `latest_price` (`valid_price_count` conta solo prezzi e quantità `> 0`).
2. Unità metriche convertibili della stessa grandezza fisica vengono normalizzate all'unità canonica:
   - Peso: `g` (`÷ 1000`), `hg` (`÷ 10`), `kg` (`× 1`) -> `kg` (`€/kg`);
   - Volume: `ml` (`÷ 1000`), `cl` (`÷ 100`), `lt` / `l` (`× 1`) -> `lt` (`€/lt`);
   - Lunghezza: `mm` (`÷ 1000`), `cm` (`÷ 100`), `m` (`× 1`) -> `m` (`€/m`).
3. Unità discrete o confezioni (`pz`, `conf`, `bt`, `vas`, `rot`, `brik`, ecc.):
   il prezzo è diviso per la quantità acquistata (`€/pz`, `€/conf`, ecc.), ma famiglie di unità diverse
   non vengono mai mescolate tra loro (`has_mixed_units = True` se coesistono più famiglie).
4. Rilevazioni storiche senza unità esplicita (`unit_name is None`):
   se convivono acquisti a peso/volume decimale (es. `0,104` o `0,150`) e acquisti a numero intero
   di confezioni (es. `1`, `4`, `12`) con scale di prezzo unitario incompatibili (rapporto mediano `>= 3x`,
   tipico di `€/kg` vs `€/confezione` su prodotti da `65 g`–`380 g`), vengono separati nei due gruppi
   omogenei (`kg` stimato vs `unità`) con `has_mixed_units = True`, evitando che il prezzo di una singola
   confezione piccola venga scambiato per il prezzo al chilo.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from statistics import median
from typing import Dict, List, Optional, Sequence, Tuple

# Mappa delle unità convertibili: codice minuscolo -> (famiglia_canonica, fattore_verso_canonica)
_CONVERTIBLE_UNITS: Dict[str, Tuple[str, Decimal]] = {
    # Massa -> kg
    "g": ("kg", Decimal("0.001")),
    "gr": ("kg", Decimal("0.001")),
    "grammo": ("kg", Decimal("0.001")),
    "grammi": ("kg", Decimal("0.001")),
    "hg": ("kg", Decimal("0.1")),
    "etto": ("kg", Decimal("0.1")),
    "etti": ("kg", Decimal("0.1")),
    "kg": ("kg", Decimal("1")),
    "chilo": ("kg", Decimal("1")),
    "chili": ("kg", Decimal("1")),
    "chilogrammo": ("kg", Decimal("1")),
    "chilogrammi": ("kg", Decimal("1")),
    # Volume -> lt
    "ml": ("lt", Decimal("0.001")),
    "millilitro": ("lt", Decimal("0.001")),
    "millilitri": ("lt", Decimal("0.001")),
    "cl": ("lt", Decimal("0.01")),
    "centilitro": ("lt", Decimal("0.01")),
    "centilitri": ("lt", Decimal("0.01")),
    "l": ("lt", Decimal("1")),
    "lt": ("lt", Decimal("1")),
    "litro": ("lt", Decimal("1")),
    "litri": ("lt", Decimal("1")),
    # Lunghezza -> m
    "mm": ("m", Decimal("0.001")),
    "millimetro": ("m", Decimal("0.001")),
    "millimetri": ("m", Decimal("0.001")),
    "cm": ("m", Decimal("0.01")),
    "centimetro": ("m", Decimal("0.01")),
    "centimetri": ("m", Decimal("0.01")),
    "m": ("m", Decimal("1")),
    "mt": ("m", Decimal("1")),
    "metro": ("m", Decimal("1")),
    "metri": ("m", Decimal("1")),
}

_UNSPECIFIED_UNIT = "unità"
_SCALE_SPLIT_RATIO = Decimal("3.0")


@dataclass(frozen=True)
class RawPriceObservation:
    batch_id: int
    purchase_price: Decimal
    quantity_purchased: Decimal
    raw_unit_code: Optional[str]
    raw_unit_name: Optional[str]
    supplier_name: Optional[str]
    formatted_date: str
    effective_date: date
    acc_rank: int
    brand_name: Optional[str] = None


@dataclass(frozen=True)
class HomogeneousPriceStats:
    valid_price_count: int
    primary_unit: Optional[str]
    has_mixed_units: bool
    distinct_units: Tuple[str, ...]
    lowest_price: Optional[Decimal]
    lowest_supplier: Optional[str]
    lowest_date: Optional[str]
    lowest_unit: Optional[str]
    avg_price: Optional[Decimal]
    latest_price: Optional[Decimal]
    latest_supplier: Optional[str]
    latest_date: Optional[str]
    latest_brand_name: Optional[str]
    latest_unit: Optional[str]


def normalize_quantity_and_unit(
    quantity_purchased: Decimal,
    raw_unit_code: Optional[str],
    raw_unit_name: Optional[str],
) -> Tuple[Decimal, Optional[str]]:
    """
    Restituisce `(normalized_quantity, canonical_unit_label)` per unità esplicite.
    Se nessuna unità è specificata, restituisce `(quantity_purchased, None)`.
    """
    for candidate in (raw_unit_code, raw_unit_name):
        if not candidate or not candidate.strip():
            continue
        clean = candidate.strip().lower()
        conv = _CONVERTIBLE_UNITS.get(clean)
        if conv is not None:
            canon_unit, factor = conv
            return quantity_purchased * factor, canon_unit

    chosen = (raw_unit_code or raw_unit_name or "").strip().lower()
    if not chosen:
        return quantity_purchased, None
    return quantity_purchased, chosen


def _is_exact_integer_qty(qty: Decimal) -> bool:
    return qty >= Decimal("1") and qty == qty.to_integral_value()


def compute_homogeneous_price_stats(
    observations: Sequence[RawPriceObservation],
) -> HomogeneousPriceStats:
    """
    Calcola `lowest_price`, `avg_price` e `latest_price` confrontando esclusivamente
    quantità e unità omogenee, ed escludendo sempre prezzi `<= 0 €` o quantità `<= 0`.
    """
    valid_entries: List[Tuple[str, Decimal, RawPriceObservation]] = []
    unspecified_frac: List[Tuple[Decimal, RawPriceObservation]] = []
    unspecified_int: List[Tuple[Decimal, RawPriceObservation]] = []

    for obs in observations:
        if obs.purchase_price is None or obs.quantity_purchased is None:
            continue
        if obs.purchase_price <= Decimal("0") or obs.quantity_purchased <= Decimal("0"):
            continue

        norm_qty, canon_unit = normalize_quantity_and_unit(
            obs.quantity_purchased,
            obs.raw_unit_code,
            obs.raw_unit_name,
        )
        if norm_qty <= Decimal("0"):
            continue

        norm_unit_price = obs.purchase_price / norm_qty
        if canon_unit is not None:
            valid_entries.append((canon_unit, norm_unit_price, obs))
        elif _is_exact_integer_qty(obs.quantity_purchased):
            unspecified_int.append((norm_unit_price, obs))
        else:
            unspecified_frac.append((norm_unit_price, obs))

    # Gestione rilevazioni senza unità esplicita: separa peso decimale vs confezioni intere
    # solo quando le due scale di prezzo differiscono nettamente (>= 3x).
    if unspecified_frac and unspecified_int:
        med_frac = Decimal(str(median([float(p) for p, _ in unspecified_frac])))
        med_int = Decimal(str(median([float(p) for p, _ in unspecified_int])))
        low_m = min(med_frac, med_int)
        high_m = max(med_frac, med_int)
        if low_m > Decimal("0") and (high_m / low_m) >= _SCALE_SPLIT_RATIO:
            for p, obs in unspecified_frac:
                valid_entries.append(("kg", p, obs))
            for p, obs in unspecified_int:
                valid_entries.append((_UNSPECIFIED_UNIT, p, obs))
        else:
            for p, obs in unspecified_frac:
                valid_entries.append((_UNSPECIFIED_UNIT, p, obs))
            for p, obs in unspecified_int:
                valid_entries.append((_UNSPECIFIED_UNIT, p, obs))
    else:
        for p, obs in unspecified_frac:
            valid_entries.append((_UNSPECIFIED_UNIT, p, obs))
        for p, obs in unspecified_int:
            valid_entries.append((_UNSPECIFIED_UNIT, p, obs))

    if not valid_entries:
        return HomogeneousPriceStats(
            valid_price_count=0,
            primary_unit=None,
            has_mixed_units=False,
            distinct_units=(),
            lowest_price=None,
            lowest_supplier=None,
            lowest_date=None,
            lowest_unit=None,
            avg_price=None,
            latest_price=None,
            latest_supplier=None,
            latest_date=None,
            latest_brand_name=None,
            latest_unit=None,
        )

    buckets: Dict[str, List[Tuple[Decimal, RawPriceObservation]]] = {}
    for u_key, u_price, obs in valid_entries:
        buckets.setdefault(u_key, []).append((u_price, obs))

    distinct_units = tuple(sorted(buckets.keys()))
    has_mixed_units = len(buckets) > 1

    # Sceglie la famiglia omogenea prevalente (maggior numero di rilevazioni valide;
    # a parità, quella con la rilevazione più recente).
    def _bucket_rank(item: Tuple[str, List[Tuple[Decimal, RawPriceObservation]]]) -> Tuple[int, date, int, int]:
        _, rows = item
        newest = max(rows, key=lambda pair: (pair[1].effective_date, pair[1].acc_rank, pair[1].batch_id))[1]
        return (len(rows), newest.effective_date, newest.acc_rank, newest.batch_id)

    primary_unit, primary_rows = max(buckets.items(), key=_bucket_rank)

    # Miglior prezzo e prezzo medio calcolati rigorosamente nel gruppo omogeneo primario
    best_price, best_obs = min(
        primary_rows,
        key=lambda pair: (pair[0], -pair[1].effective_date.toordinal(), -pair[1].batch_id),
    )
    avg_val = sum((p for p, _ in primary_rows), Decimal("0")) / Decimal(len(primary_rows))

    # Ultimo prezzo valido (più recente sull'intero storico valido, con la propria unità normalizzata)
    latest_unit, latest_price, latest_obs = max(
        valid_entries,
        key=lambda triple: (triple[2].effective_date, triple[2].acc_rank, triple[2].batch_id),
    )

    return HomogeneousPriceStats(
        valid_price_count=len(valid_entries),
        primary_unit=primary_unit,
        has_mixed_units=has_mixed_units,
        distinct_units=distinct_units,
        lowest_price=best_price.quantize(Decimal("0.01")),
        lowest_supplier=best_obs.supplier_name,
        lowest_date=best_obs.formatted_date,
        lowest_unit=primary_unit,
        avg_price=avg_val.quantize(Decimal("0.01")),
        latest_price=latest_price.quantize(Decimal("0.01")),
        latest_supplier=latest_obs.supplier_name,
        latest_date=latest_obs.formatted_date,
        latest_brand_name=latest_obs.brand_name,
        latest_unit=latest_unit,
    )
