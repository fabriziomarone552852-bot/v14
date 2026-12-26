"""
Script post-deploy idempotente per il backfill dei giudizi personali sulle marche (`v15.9.18`, `PRIV-001`).

Regole:
- Default: `--dry-run` (sola lettura, mostra cosa verrebbe migrato e quali righe restano non assegnate).
- `--apply`: richiede conferma interattiva esplicita `"SI"` (salvo `--non-interactive-yes` per i test).
- Migra ESCLUSIVAMENTE i 6 giudizi storici con autore certo confermato:
  - `admin` (2): `uova medie 6 pz / avicola del sole`, `passata pomodoro / rosso gargano`
  - `marcello` (4): `panini integrali / panificio caruso`, `mozzarella / agerola`,
    `pesto radicchio speck / eurospin`, `panini / panificio carella`
- Qualsiasi altro giudizio eventualmente presente in `shopping_product_brands.notes` viene elencato
  come `AUTORE INCERTO (NON ASSEGNATO)` e lasciato intatto senza assegnarlo a nessuno.
- Non modifica ne' cancella mai `shopping_product_brands.notes` (compatibilita' rollback).
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import sys
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.core.database import SessionLocal
from backend.core.models import import_all_models

import_all_models()

from backend.domains.shopping.brand_judgment_service import parse_legacy_brand_notes
from backend.domains.shopping.models.catalog import ShoppingUserBrandJudgment
from backend.domains.users.models import User

CONFIRMED_BRAND_JUDGMENT_AUTHORS: Dict[Tuple[str, str], str] = {
    ("uova medie 6 pz", "avicola del sole"): "admin",
    ("passata pomodoro", "rosso gargano"): "admin",
    ("panini integrali", "panificio caruso"): "marcello",
    ("mozzarella", "agerola"): "marcello",
    ("pesto radicchio speck", "eurospin"): "marcello",
    ("panini", "panificio carella"): "marcello",
}


@dataclass(frozen=True)
class PlannedMigrationRow:
    pb_id: int
    product_id: int
    product_name: str
    brand_id: int
    brand_name: str
    raw_notes: str
    sentiment: str
    clean_notes: Optional[str]
    target_username: str
    target_user_id: int
    created_at: datetime
    updated_at: Optional[datetime]
    already_migrated: bool


@dataclass(frozen=True)
class UnassignedRow:
    pb_id: int
    product_id: int
    product_name: str
    brand_id: int
    brand_name: str
    raw_notes: str
    updated_at: Optional[datetime]
    reason: str


@dataclass(frozen=True)
class BackfillPlan:
    planned: List[PlannedMigrationRow]
    unassigned: List[UnassignedRow]

    @property
    def to_insert(self) -> List[PlannedMigrationRow]:
        return [r for r in self.planned if not r.already_migrated]

    @property
    def already_present(self) -> List[PlannedMigrationRow]:
        return [r for r in self.planned if r.already_migrated]


def build_backfill_plan(db: Session) -> BackfillPlan:
    users_by_name = {
        u.username.strip().lower(): u.id
        for u in db.execute(select(User).where(User.deleted_at.is_(None))).scalars().all()
    }

    existing_keys = {
        (int(r[0]), int(r[1]), int(r[2]))
        for r in db.execute(
            select(
                ShoppingUserBrandJudgment.user_id,
                ShoppingUserBrandJudgment.product_id,
                ShoppingUserBrandJudgment.brand_id,
            )
        ).all()
    }

    legacy_rows = db.execute(
        text(
            """
            SELECT pb.id, pb.product_id, p.name_normalized AS product_name,
                   pb.brand_id, s.name_normalized AS brand_name,
                   pb.notes, pb.created_at, pb.updated_at
            FROM shopping_product_brands pb
            JOIN shopping_products p ON p.id = pb.product_id
            JOIN shopping_suppliers s ON s.id = pb.brand_id
            WHERE pb.notes IS NOT NULL AND btrim(pb.notes) <> ''
            ORDER BY pb.id ASC
            """
        )
    ).fetchall()

    planned: List[PlannedMigrationRow] = []
    unassigned: List[UnassignedRow] = []

    for row in legacy_rows:
        pb_id = int(row.id)
        product_id = int(row.product_id)
        brand_id = int(row.brand_id)
        p_norm = (row.product_name or "").strip().lower()
        b_norm = (row.brand_name or "").strip().lower()
        raw_notes = str(row.notes or "").strip()

        target_username = CONFIRMED_BRAND_JUDGMENT_AUTHORS.get((p_norm, b_norm))
        if not target_username:
            unassigned.append(
                UnassignedRow(
                    pb_id=pb_id,
                    product_id=product_id,
                    product_name=p_norm,
                    brand_id=brand_id,
                    brand_name=b_norm,
                    raw_notes=raw_notes,
                    updated_at=row.updated_at,
                    reason="non presente nella mappa autori certi (non assegnato)",
                )
            )
            continue

        target_user_id = users_by_name.get(target_username.lower())
        if target_user_id is None:
            unassigned.append(
                UnassignedRow(
                    pb_id=pb_id,
                    product_id=product_id,
                    product_name=p_norm,
                    brand_id=brand_id,
                    brand_name=b_norm,
                    raw_notes=raw_notes,
                    updated_at=row.updated_at,
                    reason=f"utente '{target_username}' non trovato nel DB",
                )
            )
            continue

        parsed = parse_legacy_brand_notes(raw_notes)
        if parsed is None:
            continue
        sentiment, clean_notes = parsed
        created_at = row.created_at or datetime.now(timezone.utc)
        already = (target_user_id, product_id, brand_id) in existing_keys

        planned.append(
            PlannedMigrationRow(
                pb_id=pb_id,
                product_id=product_id,
                product_name=p_norm,
                brand_id=brand_id,
                brand_name=b_norm,
                raw_notes=raw_notes,
                sentiment=sentiment,
                clean_notes=clean_notes,
                target_username=target_username,
                target_user_id=target_user_id,
                created_at=created_at,
                updated_at=row.updated_at or created_at,
                already_migrated=already,
            )
        )

    return BackfillPlan(planned=planned, unassigned=unassigned)


def apply_backfill_plan(db: Session, plan: BackfillPlan) -> int:
    inserted = 0
    for item in plan.to_insert:
        db.add(
            ShoppingUserBrandJudgment(
                user_id=item.target_user_id,
                product_id=item.product_id,
                brand_id=item.brand_id,
                sentiment=item.sentiment,
                notes=item.clean_notes,
                created_at=item.created_at,
                updated_at=item.updated_at,
            )
        )
        inserted += 1
    if inserted > 0:
        db.commit()
    return inserted


def print_plan(plan: BackfillPlan, *, apply_mode: bool) -> None:
    mode_label = "APPLY" if apply_mode else "DRY-RUN (sola lettura)"
    print("=" * 68)
    print(f"Backfill giudizi personali marche v15.9.18 — Modalita': {mode_label}")
    print("=" * 68)
    print(
        f"Righe mappate totali: {len(plan.planned)} "
        f"(da inserire: {len(plan.to_insert)}, gia' presenti: {len(plan.already_present)})"
    )
    for item in plan.planned:
        state = "GIA_PRESENTE" if item.already_migrated else "DA_INSERIRE"
        print(
            f"  [{state}] pb_id={item.pb_id} | {item.product_name} / {item.brand_name} "
            f"-> user={item.target_username} (id={item.target_user_id}) | "
            f"sentiment={item.sentiment} | notes={item.clean_notes!r}"
        )

    if plan.unassigned:
        print(f"\n⚠️  Giudizi NON assegnati (autore incerto): {len(plan.unassigned)}")
        for u in plan.unassigned:
            print(
                f"  [NON_ASSEGNATO] pb_id={u.pb_id} | {u.product_name} / {u.brand_name} | "
                f"raw={u.raw_notes!r} | updated_at={u.updated_at} | motivo={u.reason}"
            )
    else:
        print("\n✅ Nessun giudizio con autore incerto trovato.")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Backfill dei 6 giudizi storici sulle marche in shopping_user_brand_judgments."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Applica realmente le scritture previa conferma esplicita 'SI'.",
    )
    parser.add_argument(
        "--non-interactive-yes",
        action="store_true",
        help="Salta il prompt interattivo (riservato ai test automatici).",
    )
    args = parser.parse_args(argv)

    with SessionLocal() as db:
        plan = build_backfill_plan(db)
        print_plan(plan, apply_mode=args.apply)

        if not args.apply:
            print("\nDry-run completato: nessuna modifica scritta sul database.")
            return 0

        if not plan.to_insert:
            print("\n✅ Nessun nuovo giudizio da inserire: tabella gia' allineata.")
            return 0

        if not args.non_interactive_yes:
            answer = input(
                f"\nConfermi l'inserimento di {len(plan.to_insert)} giudizi personali "
                "in shopping_user_brand_judgments? Digita 'SI' per procedere: "
            ).strip()
            if answer != "SI":
                print("Operazione annullata dall'utente. Nessuna modifica applicata.")
                return 2

        inserted = apply_backfill_plan(db, plan)
        print(f"\n✅ Migrazione completata: {inserted} giudizi personali inseriti.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
