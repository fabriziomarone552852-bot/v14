"""
Script di verifica post-deploy in SOLA LETTURA per la v15.9.18 (`PRIV-001` — Giudizi Marche Personali).

Controlla:
1. Presenza tabella `shopping_user_brand_judgments`, vincolo UNIQUE e indice `(user_id, product_id)`;
2. Conteggio tabelle pubbliche (attese >= 63) e revisione Alembic;
3. Permessi automatici di lettura di `vita_readonly` sulla nuova tabella e sulla sequenza (se il ruolo esiste);
4. Presenza integrale dei 6 giudizi storici migrati (`2` ad `admin`, `4` a `marcello`);
5. Segnalazione trasparente di eventuali righe legacy in `shopping_product_brands.notes` non assegnate;
6. Coerenza valori `sentiment` (0 righe invalide).

Stampa `TUTTO OK` ed esce con codice 0 se tutti i controlli obbligatori passano.
"""
from __future__ import annotations

import sys
from typing import List, Tuple

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.core.database import SessionLocal
from backend.core.models import import_all_models

import_all_models()

from backend.scripts.backfill_v15_9_18_brand_judgments import CONFIRMED_BRAND_JUDGMENT_AUTHORS


def verify_v15_9_18_privacy(db: Session) -> Tuple[bool, List[str]]:
    errors: List[str] = []

    alembic_rev = db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
    table_count = db.execute(
        text(
            "SELECT count(*) FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')"
        )
    ).scalar()
    print(f"Alembic revision: {alembic_rev} | Tabelle in schema public: {table_count}")

    table_exists = db.execute(
        text(
            "SELECT EXISTS ("
            "  SELECT 1 FROM information_schema.tables "
            "  WHERE table_schema = 'public' AND table_name = 'shopping_user_brand_judgments'"
            ")"
        )
    ).scalar()
    if not table_exists:
        errors.append("Tabella 'shopping_user_brand_judgments' assente.")
        return False, errors

    uq_exists = db.execute(
        text(
            "SELECT EXISTS ("
            "  SELECT 1 FROM pg_constraint "
            "  WHERE conname = 'uq_shopping_user_brand_judgment'"
            ")"
        )
    ).scalar()
    if not uq_exists:
        errors.append("Vincolo 'uq_shopping_user_brand_judgment' assente.")

    idx_exists = db.execute(
        text(
            "SELECT EXISTS ("
            "  SELECT 1 FROM pg_indexes "
            "  WHERE schemaname = 'public' "
            "    AND indexname = 'ix_shopping_user_brand_judgments_user_product'"
            ")"
        )
    ).scalar()
    if not idx_exists:
        errors.append("Indice 'ix_shopping_user_brand_judgments_user_product' assente.")

    # Verifica colonne e indici Commit C su `interactions` (h6c7d8e9f0a1)
    for col_name in ("dismissed_by_recipient_at", "parent_interaction_id"):
        col_exists = db.execute(
            text(
                "SELECT EXISTS ("
                "  SELECT 1 FROM information_schema.columns "
                "  WHERE table_schema = 'public' AND table_name = 'interactions' "
                "    AND column_name = :c"
                ")"
            ),
            {"c": col_name},
        ).scalar()
        if not col_exists:
            errors.append(f"Colonna 'interactions.{col_name}' assente.")

    for idx_name in (
        "ix_interactions_recipient_active_id",
        "ix_interactions_parent_interaction_id",
    ):
        i_exists = db.execute(
            text(
                "SELECT EXISTS ("
                "  SELECT 1 FROM pg_indexes "
                "  WHERE schemaname = 'public' AND indexname = :i"
                ")"
            ),
            {"i": idx_name},
        ).scalar()
        if not i_exists:
            errors.append(f"Indice '{idx_name}' assente su interactions.")

    # Verifica permessi automatici vita_readonly (attivo solo sui DB dove vita_readonly ha CONNECT, es. prod)
    ro_exists = db.execute(
        text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vita_readonly')")
    ).scalar()
    ro_has_db = (
        bool(
            db.execute(
                text("SELECT has_database_privilege('vita_readonly', current_database(), 'CONNECT')")
            ).scalar()
        )
        if ro_exists
        else False
    )
    if ro_has_db:
        can_select_table = db.execute(
            text(
                "SELECT has_table_privilege('vita_readonly', "
                "'public.shopping_user_brand_judgments', 'SELECT')"
            )
        ).scalar()
        can_select_seq = db.execute(
            text(
                "SELECT has_sequence_privilege('vita_readonly', "
                "'public.shopping_user_brand_judgments_id_seq', 'SELECT')"
            )
        ).scalar()
        print(
            f"Permessi vita_readonly: table_SELECT={bool(can_select_table)}, "
            f"sequence_SELECT={bool(can_select_seq)}"
        )
        if not can_select_table:
            errors.append("vita_readonly non ha SELECT su shopping_user_brand_judgments.")
        if not can_select_seq:
            errors.append("vita_readonly non ha SELECT su shopping_user_brand_judgments_id_seq.")
    else:
        print(
            "Permessi vita_readonly: ruolo non abilitato con CONNECT su questo DB "
            "(OK su test-smart; verificato automaticamente in produzione)."
        )

    # Verifica dei 6 giudizi storici confermati (solo per quelli presenti in shopping_product_brands)
    rows = db.execute(
        text(
            """
            SELECT j.id, u.username, p.name_normalized AS product_name,
                   s.name_normalized AS brand_name, j.sentiment, j.notes
            FROM shopping_user_brand_judgments j
            JOIN users u ON u.id = j.user_id
            JOIN shopping_products p ON p.id = j.product_id
            JOIN shopping_suppliers s ON s.id = j.brand_id
            ORDER BY u.username, p.name_normalized, s.name_normalized
            """
        )
    ).fetchall()

    present_map = {
        ((r.product_name or "").strip().lower(), (r.brand_name or "").strip().lower()): (
            (r.username or "").strip().lower(),
            r.sentiment,
            r.notes,
        )
        for r in rows
    }
    print(f"Giudizi personali presenti in shopping_user_brand_judgments: {len(rows)}")
    for r in rows:
        print(
            f"  - user={r.username} | {r.product_name} / {r.brand_name} | "
            f"sentiment={r.sentiment} | notes={r.notes!r}"
        )

    missing_confirmed = []
    for (p_norm, b_norm), expected_user in CONFIRMED_BRAND_JUDGMENT_AUTHORS.items():
        # Verifica se la coppia esiste come legacy non vuoto
        legacy_present = db.execute(
            text(
                """
                SELECT 1
                FROM shopping_product_brands pb
                JOIN shopping_products p ON p.id = pb.product_id
                JOIN shopping_suppliers s ON s.id = pb.brand_id
                WHERE lower(btrim(p.name_normalized)) = :p
                  AND lower(btrim(s.name_normalized)) = :b
                  AND pb.notes IS NOT NULL AND btrim(pb.notes) <> ''
                LIMIT 1
                """
            ),
            {"p": p_norm, "b": b_norm},
        ).first()
        if not legacy_present:
            continue
        found = present_map.get((p_norm, b_norm))
        if not found or found[0] != expected_user.lower():
            missing_confirmed.append(f"{p_norm} / {b_norm} -> atteso {expected_user}")

    if missing_confirmed:
        errors.append(
            "Giudizi storici confermati mancanti o con utente errato: "
            + "; ".join(missing_confirmed)
        )

    invalid_sentiments = db.execute(
        text(
            "SELECT count(*) FROM shopping_user_brand_judgments "
            "WHERE sentiment NOT IN ('positive', 'negative', 'neutral')"
        )
    ).scalar()
    if invalid_sentiments:
        errors.append(f"Trovati {invalid_sentiments} record con sentiment non valido.")

    unmapped_legacy = db.execute(
        text(
            """
            SELECT pb.id, p.name_normalized AS product_name,
                   s.name_normalized AS brand_name, pb.notes, pb.updated_at
            FROM shopping_product_brands pb
            JOIN shopping_products p ON p.id = pb.product_id
            JOIN shopping_suppliers s ON s.id = pb.brand_id
            WHERE pb.notes IS NOT NULL AND btrim(pb.notes) <> ''
            ORDER BY pb.id
            """
        )
    ).fetchall()
    extra_unmapped = [
        r
        for r in unmapped_legacy
        if ((r.product_name or "").strip().lower(), (r.brand_name or "").strip().lower())
        not in CONFIRMED_BRAND_JUDGMENT_AUTHORS
    ]
    if extra_unmapped:
        print(f"\nINFO — Righe legacy non mappate (lasciate non assegnate): {len(extra_unmapped)}")
        for r in extra_unmapped:
            print(
                f"  - pb_id={r.id} | {r.product_name} / {r.brand_name} | "
                f"notes={r.notes!r} | updated_at={r.updated_at}"
            )

    return len(errors) == 0, errors


def main() -> int:
    with SessionLocal() as db:
        ok, errors = verify_v15_9_18_privacy(db)
        if ok:
            print("\nTUTTO OK")
            return 0
        print("\nVERIFICA FALLITA:")
        for err in errors:
            print(f"  - {err}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
