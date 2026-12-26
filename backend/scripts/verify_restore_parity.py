"""
Verifica di parità 1:1 tra un database PostgreSQL sorgente (es. `test-smart` o `family-smart`)
e un database ripristinato da zero in un container temporaneo (`pg_dump` o `.json.gz`).

Confronta in SOLA LETTURA:
1. Tutte le tabelle dello schema `public` (elenco, colonne, numero righe e SHA-256 del contenuto);
2. Tutte le sequenze (`last_value`, `is_called`), indici, vincoli, trigger e funzioni PL/pgSQL;
3. Permessi e ownership dei ruoli (`vita_app`, `vita_readonly`, `PUBLIC`, opzionale `--skip-roles`).

Uso (zero password in CLI passando SOURCE_DB_URL e RESTORED_DB_URL via env):
    python -m backend.scripts.verify_restore_parity
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection


@dataclass
class ParityReport:
    source_tables: int
    restored_tables: int
    table_diffs: List[str]
    sequence_diffs: List[str]
    index_diffs: List[str]
    constraint_diffs: List[str]
    trigger_diffs: List[str]
    function_diffs: List[str]
    permission_diffs: List[str]
    total_rows_source: int
    total_rows_restored: int
    summary_counts: Dict[str, int]

    @property
    def ok(self) -> bool:
        return not any((
            self.table_diffs, self.sequence_diffs, self.index_diffs,
            self.constraint_diffs, self.trigger_diffs, self.function_diffs, self.permission_diffs,
        ))


def _normalize_url(url: str) -> str:
    clean = url.strip()
    return "postgresql+psycopg://" + clean[len("postgresql://") :] if clean.startswith("postgresql://") else clean


def _norm_sql(sql_def: str) -> str:
    return " ".join((sql_def or "").strip().split())


def _fetch_tables(conn: Connection) -> List[str]:
    rows = conn.execute(text(
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') ORDER BY c.relname"
    )).fetchall()
    return [str(r[0]) for r in rows]


def _fetch_table_fingerprint(conn: Connection, table_name: str) -> Tuple[int, str, List[str]]:
    cols = [str(r[0]) for r in conn.execute(text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = :t ORDER BY ordinal_position"
    ), {"t": table_name}).fetchall()]
    quoted_cols = ", ".join(f'"{c}"' for c in cols)
    rows = conn.execute(text(f'SELECT {quoted_cols} FROM public."{table_name}"')).fetchall()

    serialized: List[str] = []
    for row in rows:
        parts = []
        for val in row:
            if val is None:
                parts.append("NULL")
            elif isinstance(val, (dict, list)):
                parts.append(json.dumps(val, sort_keys=True, ensure_ascii=False))
            elif hasattr(val, "isoformat"):
                parts.append(val.isoformat())
            elif isinstance(val, (bytes, memoryview)):
                parts.append(bytes(val).hex())
            else:
                parts.append(str(val))
        serialized.append("\x1f".join(parts))
    serialized.sort()

    h = hashlib.sha256()
    for line in serialized:
        h.update(line.encode("utf-8"))
        h.update(b"\n")
    return len(serialized), h.hexdigest()[:16], cols


def _fetch_schema_objects(conn: Connection) -> Dict[str, object]:
    seq_names = [str(r[0]) for r in conn.execute(text(
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'public' AND c.relkind = 'S' ORDER BY c.relname"
    )).fetchall()]
    seqs: Dict[str, Tuple[int, bool]] = {}
    for sname in seq_names:
        row = conn.execute(text(f'SELECT last_value, is_called FROM public."{sname}"')).fetchone()
        if row:
            seqs[sname] = (int(row[0]), bool(row[1]))

    indexes = {
        str(r[0]): _norm_sql(str(r[1]))
        for r in conn.execute(text(
            "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY indexname"
        )).fetchall()
    }
    constraints = {
        (str(r[0]), str(r[1])): _norm_sql(str(r[2]))
        for r in conn.execute(text(
            "SELECT c.relname, con.conname, pg_get_constraintdef(con.oid) "
            "FROM pg_constraint con JOIN pg_class c ON c.oid = con.conrelid "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND con.contype IN ('p', 'u', 'f', 'c') ORDER BY c.relname, con.conname"
        )).fetchall()
    }
    triggers = {
        (str(r[0]), str(r[1])): _norm_sql(str(r[2]))
        for r in conn.execute(text(
            "SELECT c.relname, t.tgname, pg_get_triggerdef(t.oid) "
            "FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND NOT t.tgisinternal ORDER BY c.relname, t.tgname"
        )).fetchall()
    }
    functions = {
        str(r[0]): _norm_sql(str(r[1]))
        for r in conn.execute(text(
            "SELECT p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')', pg_get_functiondef(p.oid) "
            "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = 'public' ORDER BY 1"
        )).fetchall()
    }
    return {
        "sequences": seqs,
        "indexes": indexes,
        "constraints": constraints,
        "triggers": triggers,
        "functions": functions,
    }


def _check_restored_roles(conn: Connection, app_role: str, ro_role: str) -> List[str]:
    diffs: List[str] = []
    present = {
        str(r[0])
        for r in conn.execute(text("SELECT rolname FROM pg_roles WHERE rolname = ANY(:n)"), {"n": [app_role, ro_role]}).fetchall()
    }
    for req in (app_role, ro_role):
        if req not in present:
            diffs.append(f"Ruolo mancante sul DB ripristinato: {req}")
    if diffs:
        return diffs

    if conn.execute(text("SELECT has_database_privilege('public', current_database(), 'CONNECT')")).scalar():
        diffs.append("PUBLIC possiede CONNECT sul DB ripristinato (atteso REVOKE CONNECT FROM PUBLIC)")

    tbl_rows = conn.execute(text(
        "SELECT c.relname, pg_get_userbyid(c.relowner), "
        "has_table_privilege(:app_u, c.oid, 'SELECT,INSERT,UPDATE,DELETE'), "
        "has_table_privilege(:ro_u, c.oid, 'SELECT'), has_table_privilege(:ro_u, c.oid, 'INSERT') "
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') ORDER BY c.relname"
    ), {"app_u": app_role, "ro_u": ro_role}).fetchall()

    for relname, owner_name, app_rw, ro_sel, ro_ins in tbl_rows:
        if owner_name != app_role:
            diffs.append(f"Owner tabella {relname}: '{owner_name}' (atteso '{app_role}')")
        if not app_rw:
            diffs.append(f"Ruolo {app_role} privo di RW su {relname}")
        if not ro_sel:
            diffs.append(f"Ruolo {ro_role} privo di SELECT su {relname}")
        if ro_ins:
            diffs.append(f"Ruolo {ro_role} possiede INSERT su {relname} (atteso sola lettura)")
    return diffs


def compare_databases(
    source_url: str,
    restored_url: str,
    *,
    app_role: str = "vita_app",
    ro_role: str = "vita_readonly",
    check_roles: bool = True,
    ignore_sequence_is_called: bool = False,
) -> ParityReport:
    src_eng = create_engine(_normalize_url(source_url), pool_pre_ping=True)
    dst_eng = create_engine(_normalize_url(restored_url), pool_pre_ping=True)
    try:
        with src_eng.connect() as s_conn, dst_eng.connect() as d_conn:
            s_tables, d_tables = _fetch_tables(s_conn), _fetch_tables(d_conn)
            table_diffs: List[str] = [
                f"Tabella mancante nel ripristinato: {t}" for t in sorted(set(s_tables) - set(d_tables))
            ] + [
                f"Tabella extra nel ripristinato: {t}" for t in sorted(set(d_tables) - set(s_tables))
            ]

            total_src_rows = total_dst_rows = 0
            for t in sorted(set(s_tables) & set(d_tables)):
                sc, sh, scols = _fetch_table_fingerprint(s_conn, t)
                dc, dh, dcols = _fetch_table_fingerprint(d_conn, t)
                total_src_rows += sc
                total_dst_rows += dc
                if scols != dcols:
                    table_diffs.append(f"Colonne diverse in {t}: src={scols} vs dst={dcols}")
                elif sc != dc:
                    table_diffs.append(f"Righe diverse in {t}: src={sc} vs dst={dc}")
                elif sh != dh:
                    table_diffs.append(f"Hash contenuto diverso in {t}: src={sh} vs dst={dh} ({sc} righe)")

            s_obj, d_obj = _fetch_schema_objects(s_conn), _fetch_schema_objects(d_conn)
            s_seqs: Dict[str, Tuple[int, bool]] = s_obj["sequences"]  # type: ignore[assignment]
            d_seqs: Dict[str, Tuple[int, bool]] = d_obj["sequences"]  # type: ignore[assignment]
            seq_diffs: List[str] = []
            for name in sorted(set(s_seqs) | set(d_seqs)):
                if name not in d_seqs:
                    seq_diffs.append(f"Sequenza mancante: {name}")
                elif name not in s_seqs:
                    seq_diffs.append(f"Sequenza extra: {name}")
                else:
                    sv, scalled = s_seqs[name]
                    dv, dcalled = d_seqs[name]
                    if sv != dv or (not ignore_sequence_is_called and scalled != dcalled):
                        seq_diffs.append(f"Sequenza {name}: src=({sv}, is_called={scalled}) vs dst=({dv}, is_called={dcalled})")

            s_idx, d_idx = s_obj["indexes"], d_obj["indexes"]
            index_diffs = [
                f"Indice {k}: src={s_idx.get(k)!r} vs dst={d_idx.get(k)!r}"  # type: ignore[union-attr]
                for k in sorted(set(s_idx) | set(d_idx)) if s_idx.get(k) != d_idx.get(k)  # type: ignore[arg-type,union-attr]
            ]
            s_con, d_con = s_obj["constraints"], d_obj["constraints"]
            con_diffs = [
                f"Vincolo {k[0]}.{k[1]}: src={s_con.get(k)!r} vs dst={d_con.get(k)!r}"  # type: ignore[union-attr]
                for k in sorted(set(s_con) | set(d_con)) if s_con.get(k) != d_con.get(k)  # type: ignore[arg-type,union-attr]
            ]
            s_trg, d_trg = s_obj["triggers"], d_obj["triggers"]
            trg_diffs = [
                f"Trigger {k[0]}.{k[1]}: src={s_trg.get(k)!r} vs dst={d_trg.get(k)!r}"  # type: ignore[union-attr]
                for k in sorted(set(s_trg) | set(d_trg)) if s_trg.get(k) != d_trg.get(k)  # type: ignore[arg-type,union-attr]
            ]
            s_fn, d_fn = s_obj["functions"], d_obj["functions"]
            fn_diffs = [
                f"Funzione {k}: definizione diversa o mancante"
                for k in sorted(set(s_fn) | set(d_fn)) if s_fn.get(k) != d_fn.get(k)  # type: ignore[arg-type,union-attr]
            ]
            perm_diffs = _check_restored_roles(d_conn, app_role, ro_role) if check_roles else []

            return ParityReport(
                source_tables=len(s_tables), restored_tables=len(d_tables),
                table_diffs=table_diffs, sequence_diffs=seq_diffs, index_diffs=index_diffs,
                constraint_diffs=con_diffs, trigger_diffs=trg_diffs, function_diffs=fn_diffs,
                permission_diffs=perm_diffs, total_rows_source=total_src_rows, total_rows_restored=total_dst_rows,
                summary_counts={
                    "tables": len(d_tables), "sequences": len(d_seqs), "indexes": len(d_idx),  # type: ignore[arg-type]
                    "constraints": len(d_con), "triggers": len(d_trg), "functions": len(d_fn),  # type: ignore[arg-type]
                },
            )
    finally:
        src_eng.dispose()
        dst_eng.dispose()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Verifica parità 1:1 tra DB sorgente e DB ripristinato.")
    parser.add_argument("--source-url", default=os.environ.get("SOURCE_DB_URL", ""))
    parser.add_argument("--restored-url", default=os.environ.get("RESTORED_DB_URL", ""))
    parser.add_argument("--app-role", default="vita_app")
    parser.add_argument("--ro-role", default="vita_readonly")
    parser.add_argument("--skip-roles", action="store_true")
    parser.add_argument("--json-out", action="store_true")
    args = parser.parse_args(argv)

    if not args.source_url or not args.restored_url:
        print("ERRORE: fornire SOURCE_DB_URL e RESTORED_DB_URL (via env o flag).", file=sys.stderr)
        return 2

    rep = compare_databases(
        args.source_url, args.restored_url,
        app_role=args.app_role, ro_role=args.ro_role, check_roles=not args.skip_roles,
    )
    if args.json_out:
        print(json.dumps(rep.__dict__ | {"ok": rep.ok}, indent=2, ensure_ascii=False))
    else:
        print("=== CONFRONTO PARITÀ RIPRISTINO DATABASE ===")
        print(f"Tabelle:  src={rep.source_tables} | dst={rep.restored_tables} | diff={len(rep.table_diffs)}")
        print(f"Righe:    src={rep.total_rows_source} | dst={rep.total_rows_restored}")
        print(
            f"Oggetti:  seq={rep.summary_counts['sequences']} (diff={len(rep.sequence_diffs)}) | "
            f"idx={rep.summary_counts['indexes']} (diff={len(rep.index_diffs)}) | "
            f"con={rep.summary_counts['constraints']} (diff={len(rep.constraint_diffs)}) | "
            f"trg={rep.summary_counts['triggers']} (diff={len(rep.trigger_diffs)}) | "
            f"fn={rep.summary_counts['functions']} (diff={len(rep.function_diffs)}) | "
            f"perm_diff={len(rep.permission_diffs)}"
        )
        for label, items in (
            ("TABELLE", rep.table_diffs), ("SEQUENZE", rep.sequence_diffs),
            ("INDICI", rep.index_diffs), ("VINCOLI", rep.constraint_diffs),
            ("TRIGGER", rep.trigger_diffs), ("FUNZIONI", rep.function_diffs),
            ("PERMESSI", rep.permission_diffs),
        ):
            if items:
                print(f"\n--- Differenze {label} ({len(items)}) ---")
                for it in items[:25]:
                    print(f"  - {it}")
                if len(items) > 25:
                    print(f"  ... e altre {len(items) - 25} differenze")
        print("\nTUTTO OK — PARITÀ 1:1 VERIFICATA" if rep.ok else "\nDIFFERENZE RILEVATE — VERIFICA SOPRA")
    return 0 if rep.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
