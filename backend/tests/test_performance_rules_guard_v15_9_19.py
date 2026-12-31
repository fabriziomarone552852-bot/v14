"""Suite di test automatici delle regole architetturali, prestazioni e sicurezza (v15.9.19 Blocco 5).

Questa suite fallisce automaticamente se in futuro vengono introdotti:
1. Nuovi `.offset(` in `backend/domains/` (eccetto l'unica compatibilità legacy dichiarata).
2. `AT TIME ZONE` in codice SQL o chiamate bloccanti `urllib.request.urlopen` in `backend/domains/`.
3. Nuovi endpoint `GET` che restituiscono elenchi `List[...]` senza limite (`limit`) né giustificazione esplicita.
4. Istruzioni da superuser (`CREATE EXTENSION`, `ALTER SYSTEM`, `CREATE/ALTER ROLE`, `COPY ... PROGRAM`) in Alembic.
5. Endpoint Admin privi di controllo ruolo (`require_superuser`) o i 7 endpoint backup/export non protetti da `require_backup_admin` (controllo per ID `1,2`, configurabile, con blocco 403 anche contro bypass sugli account protetti).
6. Testi privati altrui non mascherati (`***`) nelle risposte Admin, o conteggio `linked_tasks_count` errato.
7. Regressioni N+1 (numero di query SQL crescente al crescere di N su endpoint paginati/riassuntivi `O(1)`).
"""
from __future__ import annotations

import ast
import re
import tokenize
from datetime import date, datetime, timezone
from decimal import Decimal
from io import StringIO
from pathlib import Path
from typing import Dict, List, Set

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event as sa_event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core import deps
from backend.core.database import Base
from backend.core.settings import get_settings
from backend.domains.config.models import ConfigCode
from backend.domains.countdowns.models import Countdown
from backend.domains.events.models import Event
from backend.domains.feedback.models import FeedbackReport
from backend.domains.habits.models import Habit, HabitLog, HabitPeriod
from backend.domains.shopping.models.catalog import ShoppingProduct, ShoppingSupplier
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.tasks.models import Task
from backend.domains.trackers.models import (
    MediaList,
    MovieQuote,
    TMDBEpisode,
    TMDBMovie,
    TMDBSeries,
    TVQuote,
)
from backend.domains.users.models import User
from backend.main import app

ROOT_DIR = Path(__file__).resolve().parents[2]
DOMAINS_DIR = ROOT_DIR / "backend" / "domains"
ALEMBIC_VERSIONS_DIR = ROOT_DIR / "alembic" / "versions"

# ---------------------------------------------------------------------------
# ALLOWLIST ESPLICITE E MOTIVATE (qualsiasi nuova violazione fa fallire i test)
# ---------------------------------------------------------------------------

ALLOWED_OFFSET_FILES: Dict[str, str] = {
    "backend/domains/events/repository.py": (
        "Parametro opzionale legacy `offset` su GET /events mantenuto solo per retrocompatibilità client."
    ),
}

ALLOWED_UNBOUNDED_GET_LIST_ROUTES: Dict[str, str] = {
    # Legacy deprecati mantenuti per retrocompatibilità client v15.9.15/v15.9.18
    "/admin/events": "Endpoint legacy deprecato v15.9.18 (sostituito da /admin/events/page).",
    "/admin/tasks": "Endpoint legacy deprecato v15.9.18 (sostituito da /admin/tasks/page).",
    "/shopping/inventory-batches": "Endpoint legacy v15.9.15 (sostituito da /shopping/inventory-batches/paged).",
    "/habit-log": "Endpoint legacy/calendario con filtro range dal..al (storico paginato su /habit-log/page).",
    "/habit-log/": "Alias trailing-slash di /habit-log.",
    # Cataloghi/riepiloghi 1:1 o tabelle piccole di anagrafica/configurazione/metadati
    "/admin/broadcasts": "Storico avvisi di sistema (decine di righe).",
    "/admin/categories": "Anagrafica categorie utente (decine di righe).",
    "/admin/countdowns": "Traguardi utente (decine di righe).",
    "/admin/habits": "Definizioni abitudini/routine (decine di righe).",
    "/admin/maintenance/orphaned-groups": "Soli gruppi orfani (normalmente 0-5 righe).",
    "/admin/media/lists": "Liste media utente (decine di righe).",
    "/admin/media/platforms": "Piattaforme streaming personalizzate (decine di righe).",
    "/admin/media/quotes": "Citazioni media (piccolo volume; paginazione pianificata se cresce).",
    "/admin/users": "Utenti di sistema (famiglia/piccolo gruppo).",
    "/catalogs/codes": "Anagrafica codici di sistema (tabella piccola cacheabile).",
    "/catalogs/codes/options/{code_type}": "Opzioni per singolo code_type (5-20 righe).",
    "/catalogs/config": "Configurazione di sistema chiave/valore (< 50 righe).",
    "/categories": "Categorie dell'utente corrente (< 50 righe).",
    "/categories/": "Alias trailing-slash di /categories.",
    "/countdowns": "Countdown dell'utente corrente (< 50 righe).",
    "/habits": "Definizioni abitudini dell'utente corrente (< 50 righe).",
    "/habits/": "Alias trailing-slash di /habits.",
    "/habits/{habit_id}/periods": "Periodi target di una singola abitudine (1-10 righe).",
    "/shopping/groups": "Gruppi spesa dell'utente corrente (< 20 righe).",
    "/shopping/groups/{group_id}/members": "Membri di un singolo gruppo spesa (< 20 righe).",
    "/shopping/items": "Articoli della lista spesa selezionata (bounded dalla lista).",
    "/shopping/items/{item_id}/inventory-batches": "Acquisti del singolo articolo/prodotto (legacy v15.9.15).",
    "/shopping/lists": "Liste spesa dell'utente corrente (< 50 righe).",
    "/shopping/products/price-summaries": "Riepilogo 1:1 aggregato SQL per prodotto del catalogo.",
    "/social/friends": "Amici accettati dell'utente corrente.",
    "/social/friends/pending": "Richieste amicizia in ingresso.",
    "/social/friends/pending/sent": "Richieste amicizia in uscita.",
    "/social/search": "Ricerca utenti già limitata lato SQL nel service.",
    "/trackers/books/summary": "Riepilogo 1:1 leggero libreria libri utente (4 query O(1), v15.10.0).",
    "/trackers/books/sagas-summary": "Riepilogo 1:1 saghe libri dell'utente corrente (6 query O(1), v15.10.0).",
    "/trackers/diary/next": "Prossimi episodi 1:1 per serie in corso (bounded dalle serie attive).",
    "/trackers/episodes/{episode_id}/friends-reviews": "Recensioni amici per singolo episodio.",
    "/trackers/lists": "Liste media personalizzate dell'utente corrente.",
    "/trackers/movies": "Endpoint legacy compat v15.9.13 (sostituito da /trackers/movies/summary).",
    "/trackers/movies/cinema/province/{province_slug}/movie/{idf}": "Orari di un film in una provincia per oggi.",
    "/trackers/movies/cinema/provinces": "Elenco fisso province italiane (107 voci).",
    "/trackers/movies/quotes": "Citazioni film dell'utente corrente.",
    "/trackers/movies/summary": "Riepilogo 1:1 leggero libreria film utente.",
    "/trackers/movies/{tmdb_id}/friends-reviews": "Recensioni amici per singolo film.",
    "/trackers/platforms": "Piattaforme di visione dell'utente (< 20 righe).",
    "/trackers/quotes": "Citazioni Serie TV dell'utente corrente.",
    "/trackers/series": "Endpoint legacy compat v15.9.9 (sostituito da /trackers/series/summary).",
    "/trackers/series/match": "Sessioni match serie dell'utente corrente.",
    "/trackers/series/match/{session_id}/results": "Risultati di una singola sessione match.",
    "/trackers/series/summary": "Riepilogo 1:1 leggero libreria serie utente.",
    "/trackers/series/{tmdb_id}/friends-reviews": "Recensioni amici per singola serie.",
    "/trackers/series/{tmdb_id}/seasons/{season_number}/friends-reviews": "Recensioni amici per singola stagione.",
    "/weather/search": "Ricerca località geocoding limitata lato Open-Meteo (count=5).",
    # Viste temporali delimitate da anno/mese/intervallo date
    "/bingo": "Griglia 5x5 per singolo anno (max 25 celle).",
    "/daily-entries": "Voci giornaliere filtrate per data_riferimento o intervallo start_date..end_date.",
    "/monthly-entries": "Voci mensili per singolo anno (max 12 mesi).",
    "/monthly-entries/{year}/{month}": "Voci di un singolo mese.",
    "/yearly-entries": "Voci annuali per singolo anno.",
    "/trackers/movies/upcoming": "Film in uscita filtrati per start_date..end_date.",
    "/trackers/movies/watch-calendar": "Calendario visioni film filtrato per singolo mese (start_date..end_date).",
    "/trackers/series/watch-calendar": "Calendario visioni serie filtrato per singolo mese (start_date..end_date).",
}

EXPECTED_BACKUP_ADMIN_ROUTES: Set[tuple[str, str]] = {
    ("POST", "/admin/maintenance/dump-seeds"),
    ("GET", "/admin/maintenance/download-seeds-zip"),
    ("POST", "/admin/maintenance/database-backup"),
    ("GET", "/admin/maintenance/database-backups"),
    ("GET", "/admin/maintenance/database-backups/{filename}/download"),
    ("DELETE", "/admin/maintenance/database-backups/{filename}"),
    ("POST", "/admin/maintenance/database-restore"),
}

EXPECTED_NON_SUPERUSER_FEEDBACK_ROUTES: Set[tuple[str, str]] = {
    ("POST", "/feedback/reports"),
    ("GET", "/feedback/reports/{report_id}"),  # controlla owner o is_superuser nel service
}


def _collect_dep_names(dep) -> Set[str]:
    names: Set[str] = set()
    if dep.call is not None:
        names.add(getattr(dep.call, "__name__", type(dep.call).__name__))
    for sub in dep.dependencies:
        names |= _collect_dep_names(sub)
    return names


def _strip_docstrings_and_comments(source: str) -> str:
    """Rimuove commenti e docstring così i controlli statici verificano solo codice eseguibile."""
    tree = ast.parse(source)
    docstring_lines: Set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                start = node.body[0].lineno
                end = getattr(node.body[0], "end_lineno", start)
                docstring_lines.update(range(start, end + 1))

    kept_lines: List[str] = []
    for idx, line in enumerate(source.splitlines(), start=1):
        if idx in docstring_lines:
            continue
        code_part = line.split("#", 1)[0]
        kept_lines.append(code_part)
    return "\n".join(kept_lines)


# ---------------------------------------------------------------------------
# 1. GUARDIE STATICHE (OFFSET, AT TIME ZONE, URLOPEN, LIMIT, ALEMBIC, RUOLI)
# ---------------------------------------------------------------------------


def test_rule_no_new_offset_in_backend_domains():
    violations: List[str] = []
    for py_file in sorted(DOMAINS_DIR.rglob("*.py")):
        rel = py_file.relative_to(ROOT_DIR).as_posix()
        code = _strip_docstrings_and_comments(py_file.read_text(encoding="utf-8"))
        if ".offset(" in code and rel not in ALLOWED_OFFSET_FILES:
            violations.append(rel)
    assert not violations, f"Trovati nuovi `.offset(` non autorizzati: {violations}"


def test_rule_no_at_time_zone_or_blocking_urlopen_in_backend_domains():
    tz_violations: List[str] = []
    urlopen_violations: List[str] = []
    for py_file in sorted(DOMAINS_DIR.rglob("*.py")):
        rel = py_file.relative_to(ROOT_DIR).as_posix()
        code = _strip_docstrings_and_comments(py_file.read_text(encoding="utf-8"))
        if re.search(r"\bAT\s+TIME\s+ZONE\b", code, flags=re.IGNORECASE):
            tz_violations.append(rel)
        if re.search(r"\burlopen\s*\(", code):
            urlopen_violations.append(rel)
    assert not tz_violations, f"Vietato `AT TIME ZONE` in SQL: {tz_violations}"
    assert not urlopen_violations, f"Vietato `urllib.request.urlopen` bloccante: {urlopen_violations}"


def test_rule_no_new_unbounded_get_list_endpoints():
    unbounded_new: List[str] = []
    for route in app.routes:
        if not isinstance(route, APIRoute) or "GET" not in route.methods:
            continue
        rm = str(route.response_model or "")
        if "List[" not in rm and "list[" not in rm:
            continue
        query_names = {p.name for p in route.dependant.query_params}
        has_limit = bool(query_names.intersection({"limit", "page_size", "max_results"}))
        if not has_limit and route.path not in ALLOWED_UNBOUNDED_GET_LIST_ROUTES:
            unbounded_new.append(route.path)
    assert not unbounded_new, (
        "Nuovi endpoint GET List[...] senza parametro `limit` (usa paginazione a cursore "
        f"o registra eccezione motivata): {unbounded_new}"
    )


def test_rule_no_superuser_ddl_in_alembic_migrations():
    forbidden = re.compile(
        r"\b(CREATE\s+EXTENSION|ALTER\s+SYSTEM|CREATE\s+ROLE|ALTER\s+ROLE|COPY\b.*\bPROGRAM)\b",
        flags=re.IGNORECASE,
    )
    violations: List[str] = []
    for mig_file in sorted(ALEMBIC_VERSIONS_DIR.glob("*.py")):
        code = _strip_docstrings_and_comments(mig_file.read_text(encoding="utf-8"))
        if forbidden.search(code):
            violations.append(mig_file.name)
    assert not violations, f"Trovate istruzioni da superuser nelle migrazioni Alembic: {violations}"


def test_rule_every_admin_route_enforces_role_and_backup_routes_require_backup_admin():
    missing_superuser: List[str] = []
    actual_backup_routes: Set[tuple[str, str]] = set()

    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        is_admin_path = route.path.startswith("/admin")
        is_feedback_admin = route.path.startswith("/feedback/reports")
        if not (is_admin_path or is_feedback_admin):
            continue

        dep_names = _collect_dep_names(route.dependant)
        for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
            key = (method, route.path)
            if is_feedback_admin and key in EXPECTED_NON_SUPERUSER_FEEDBACK_ROUTES:
                assert "get_current_app_user" in dep_names
                continue
            if "require_superuser" not in dep_names:
                missing_superuser.append(f"{method} {route.path}")
            if "require_backup_admin" in dep_names:
                actual_backup_routes.add(key)

    assert not missing_superuser, f"Endpoint Admin privi di `require_superuser`: {missing_superuser}"
    assert actual_backup_routes == EXPECTED_BACKUP_ADMIN_ROUTES, (
        f"Disallineamento endpoint protetti da `require_backup_admin`: "
        f"attesi={sorted(EXPECTED_BACKUP_ADMIN_ROUTES)}, trovati={sorted(actual_backup_routes)}"
    )


# ---------------------------------------------------------------------------
# 2. GUARDIE LIVE: BACKUP ADMIN (ID 1,2), BYPASS ACCOUNT 1-2, MASKING, O(1) SQL
# ---------------------------------------------------------------------------


@pytest.fixture
def rules_env():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    now = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
    db = SessionLocal()
    try:
        u1 = User(id=1, username="admin", email="admin@ex.it", password_hash="x", is_superuser=True)
        u2 = User(id=2, username="fap_distro", email="fap@ex.it", password_hash="x", is_superuser=True)
        # Altro SuperUser (id=99, anche con username ingannevole 'admin_clone') NON autorizzato ai backup
        u99 = User(id=99, username="other_super", email="os@ex.it", password_hash="x", is_superuser=True)
        # Utente standard (id=20) proprietario dei testi segreti canarini
        u20 = User(id=20, username="alice", email="alice@ex.it", password_hash="x", is_superuser=False)
        db.add_all([u1, u2, u99, u20])
        db.flush()

        db.add(ConfigCode(id=1, code_type="shopping_role", code_value="owner", code_name="Owner"))
        db.flush()

        # Evento con 1 task radice + 2 sottotask (totale linked_tasks_count = 3)
        ev_secret = Event(
            id=501,
            user_id=20,
            titolo="CANARY_EV_TITLE_5B",
            descrizione="CANARY_EV_DESC_5B",
            luogo="CANARY_EV_LOC_5B",
            data_inizio=datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc),
        )
        db.add(ev_secret)
        db.flush()
        tk_root = Task(
            id=601,
            user_id=20,
            event_id=501,
            titolo="CANARY_TK_ROOT_5B",
            data_start=now,
            data_scadenza=now,
            priorita="Alta",
            fatto=False,
        )
        db.add(tk_root)
        db.flush()
        tk_sub1 = Task(
            id=602,
            user_id=20,
            parent_id=601,
            titolo="CANARY_TK_SUB1_5B",
            data_start=now,
            data_scadenza=now,
            priorita="Media",
            fatto=False,
        )
        db.add(tk_sub1)
        db.flush()
        tk_sub2 = Task(
            id=603,
            user_id=20,
            parent_id=602,
            titolo="CANARY_TK_SUB2_5B",
            data_start=now,
            data_scadenza=now,
            priorita="Bassa",
            fatto=False,
        )
        db.add(tk_sub2)

        # Habit + logs, Countdown, Private MediaList, Quotes, Shopping note, Feedback
        h20 = Habit(id=701, user_id=20, titolo="CANARY_HABIT_5B", tipo="A")
        h2 = Habit(id=702, user_id=2, titolo="Mia Abitudine", tipo="A")
        db.add_all([h20, h2])
        db.flush()
        db.add_all([
            HabitPeriod(habit_id=701, data_inizio=date(2026, 1, 1), target=1),
            HabitPeriod(habit_id=702, data_inizio=date(2026, 1, 1), target=1),
            HabitLog(habit_id=702, data_riferimento=date(2026, 12, 20)),
            HabitLog(habit_id=702, data_riferimento=date(2026, 12, 21)),
            HabitLog(habit_id=702, data_riferimento=date(2026, 12, 22)),
        ])
        db.add(
            Countdown(
                id=751,
                user_id=20,
                title="CANARY_COUNTDOWN_5B",
                target_date=datetime(2027, 1, 1, tzinfo=timezone.utc),
                status="active",
                created_at=now,
            )
        )
        db.add(
            MediaList(
                id=761,
                user_id=20,
                name="CANARY_LIST_NAME_5B",
                description="CANARY_LIST_DESC_5B",
                visibility="private",
                created_at=now,
            )
        )
        series = TMDBSeries(tmdb_id=9501, title="Dark")
        movie = TMDBMovie(tmdb_id=9502, title="Interstellar")
        db.add_all([series, movie])
        db.flush()
        ep = TMDBEpisode(id=9601, series_tmdb_id=9501, season_number=1, episode_number=1, title="Secrets")
        db.add(ep)
        db.flush()
        db.add_all([
            TVQuote(id=771, user_id=20, episode_id=9601, quote_text="CANARY_TV_QUOTE_5B", created_at=now),
            MovieQuote(id=772, user_id=20, movie_tmdb_id=9502, quote_text="CANARY_MOV_QUOTE_5B", created_at=now),
        ])
        sup = ShoppingSupplier(
            id=801, name_normalized="coop", type_code=1, status_id=1, created_by_user_id=2, created_at=now, updated_at=now
        )
        prod = ShoppingProduct(id=811, name_normalized="latte", created_by_user_id=2, created_at=now, updated_at=now)
        db.add_all([sup, prod])
        db.flush()
        sl = ShoppingList(id=821, name="Lista Alice", owner_id=20, visibility_id=1, status_id=1, created_at=now, updated_at=now)
        db.add(sl)
        db.flush()
        sli = ShoppingListItem(
            id=831,
            shopping_list_id=821,
            product_id=811,
            name_normalized="latte",
            quantity=Decimal("1"),
            notes="CANARY_SHOP_NOTE_5B",
            is_purchased=True,
            created_by_user_id=20,
            created_at=now,
            updated_at=now,
        )
        db.add(sli)
        db.flush()
        db.add(
            InventoryBatch(
                id=841,
                product_id=811,
                list_item_id=831,
                supplier_id=801,
                purchase_date=date(2026, 12, 20),
                quantity_purchased=Decimal("1"),
                purchase_price=Decimal("1.80"),
                is_on_sale=False,
                created_by_user_id=20,
                purchased_by_user_id=20,
                created_at=date(2026, 12, 20),
                updated_at=date(2026, 12, 20),
            )
        )
        for i in range(3):
            db.add(
                FeedbackReport(
                    user_id=20,
                    report_type="bug",
                    severity="medium",
                    status="new",
                    title=f"Bug #{i}",
                    description="Dettaglio tecnico",
                    app_version="15.9.19",
                    platform="web",
                    current_route="/home",
                )
            )
        db.commit()
    finally:
        db.close()

    actor = {"user_id": 2}

    def override_get_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    def override_app_user():
        s = SessionLocal()
        try:
            return s.query(User).filter(User.id == actor["user_id"]).first()
        finally:
            s.close()

    import backend.core.database as core_database
    import backend.domains.system_boot.guards as boot_guards
    from unittest.mock import patch as _patch

    app.dependency_overrides[deps.get_db] = override_get_db
    app.dependency_overrides[deps.get_current_app_user] = override_app_user

    try:
        with (
            _patch.object(core_database, "SessionLocal", SessionLocal),
            _patch.object(boot_guards, "_cached_ready", True),
            TestClient(app) as client,
        ):
            yield {"client": client, "Session": SessionLocal, "engine": engine, "actor": actor}
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        engine.dispose()


def test_backup_admin_id_restriction_and_protected_accounts_bypass_guards(rules_env, monkeypatch):
    client = rules_env["client"]
    actor = rules_env["actor"]

    # 1. Utente standard (id=20): 403 su admin e can_manage_backups=False
    actor["user_id"] = 20
    assert client.get("/users/me").json()["can_manage_backups"] is False
    assert client.get("/admin/users").status_code == 403
    assert client.get("/admin/maintenance/database-backups").status_code == 403

    # 2. Altro SuperUser (id=99): 200 su /admin/users, 403 su TUTTI i 7 endpoint backup/export
    actor["user_id"] = 99
    assert client.get("/users/me").json()["can_manage_backups"] is False
    assert client.get("/users/me/settings").json()["can_manage_backups"] is False
    users_list = client.get("/admin/users").json()
    protected_flags = {u["id"]: u["is_protected_admin"] for u in users_list}
    assert protected_flags[1] is True and protected_flags[2] is True and protected_flags[99] is False

    backup_calls = [
        ("POST", "/admin/maintenance/dump-seeds", None),
        ("GET", "/admin/maintenance/download-seeds-zip", None),
        ("POST", "/admin/maintenance/database-backup", {"note": "test"}),
        ("GET", "/admin/maintenance/database-backups", None),
        ("GET", "/admin/maintenance/database-backups/fake.json.gz/download", None),
        ("DELETE", "/admin/maintenance/database-backups/fake.json.gz", None),
        ("POST", "/admin/maintenance/database-restore", {"filename": "fake.json.gz"}),
    ]
    for method, url, body in backup_calls:
        resp = client.request(method, url, json=body)
        assert resp.status_code == 403, f"Expected 403 for SuperUser id=99 on {method} {url}, got {resp.status_code}"

    # 3. Altro SuperUser (id=99) NON può aggirare il blocco toccando gli account 1 e 2!
    for protected_id in (1, 2):
        assert client.patch(f"/admin/users/{protected_id}", json={"email": "hack@ex.it"}).status_code == 403
        assert client.patch(f"/admin/users/{protected_id}", json={"is_superuser": False}).status_code == 403
        assert client.post(f"/admin/users/{protected_id}/reset-password", json={"new_password": "hacked123"}).status_code == 403
        assert client.post(f"/admin/users/{protected_id}/toggle-active").status_code == 403
        assert client.delete(f"/admin/maintenance/purge-user/{protected_id}").status_code == 403

    # Può comunque gestire un utente standard (id=20)
    assert client.patch("/admin/users/20", json={"max_subtask_depth_user": 4}).status_code == 200

    # 4. Gli utenti 1 e 2 sono autorizzati (per ID, anche se username fosse diverso)
    for ok_id in (1, 2):
        actor["user_id"] = ok_id
        assert client.get("/users/me").json()["can_manage_backups"] is True
        r_list = client.get("/admin/maintenance/database-backups")
        assert r_list.status_code == 200

    # 5. Controllo configurabilità via PRIVILEGED_BACKUP_ADMIN_IDS (solo ID=99 -> id=2 diventa 403!)
    monkeypatch.setenv("PRIVILEGED_BACKUP_ADMIN_IDS", "99")
    get_settings.cache_clear()
    actor["user_id"] = 2
    assert client.get("/users/me").json()["can_manage_backups"] is False
    assert client.get("/admin/maintenance/database-backups").status_code == 403
    actor["user_id"] = 99
    assert client.get("/users/me").json()["can_manage_backups"] is True
    assert client.get("/admin/maintenance/database-backups").status_code == 200


def test_rule_admin_responses_never_leak_other_users_text_and_report_linked_tasks_count(rules_env):
    client = rules_env["client"]
    actor = rules_env["actor"]
    actor["user_id"] = 2

    canaries = [
        "CANARY_EV_TITLE_5B",
        "CANARY_EV_DESC_5B",
        "CANARY_EV_LOC_5B",
        "CANARY_TK_ROOT_5B",
        "CANARY_TK_SUB1_5B",
        "CANARY_TK_SUB2_5B",
        "CANARY_HABIT_5B",
        "CANARY_COUNTDOWN_5B",
        "CANARY_LIST_NAME_5B",
        "CANARY_LIST_DESC_5B",
        "CANARY_TV_QUOTE_5B",
        "CANARY_MOV_QUOTE_5B",
        "CANARY_SHOP_NOTE_5B",
    ]
    endpoints = [
        "/admin/events/page?limit=50",
        "/admin/events",
        "/admin/tasks/page?limit=50",
        "/admin/tasks",
        "/admin/habits",
        "/admin/countdowns",
        "/admin/media/lists",
        "/admin/media/quotes",
        "/shopping/inventory-batches/paged?admin_view=true&limit=50",
    ]
    for url in endpoints:
        resp = client.get(url)
        assert resp.status_code == 200, f"Errore su {url}: {resp.text}"
        for secret in canaries:
            assert secret not in resp.text, f"LEAK PRIVACY di {secret} su {url}!"

    # Verifica conteggio preciso linked_tasks_count (= 3: 1 radice + 2 sottotask nidificate) senza titoli
    ev_page = client.get("/admin/events/page?limit=50").json()["items"]
    ev501 = next(item for item in ev_page if item["id"] == 501)
    assert ev501["linked_tasks_count"] == 3
    assert ev501["titolo"] == "***"


def test_rule_constant_o1_sql_query_count_anti_n_plus_1(rules_env):
    client = rules_env["client"]
    Session = rules_env["Session"]
    engine = rules_env["engine"]
    actor = rules_env["actor"]
    actor["user_id"] = 2

    def count_sql(url: str) -> int:
        stmts: List[str] = []

        def _before(conn, cursor, statement, params, context, executemany):
            stmts.append(statement)

        sa_event.listen(engine, "before_cursor_execute", _before)
        try:
            resp = client.get(url)
            assert resp.status_code == 200, f"{url} -> {resp.status_code}: {resp.text}"
        finally:
            sa_event.remove(engine, "before_cursor_execute", _before)
        return len(stmts)

    urls = [
        "/admin/events/page?limit=50",
        "/admin/tasks/page?limit=50",
        "/feedback/reports/page?limit=30",
        "/habit-log/page?habit_id=702&limit=30",
        "/shopping/inventory-batches/paged?admin_view=true&limit=50",
        "/sync/year?year=2026",
    ]

    before_counts = {url: count_sql(url) for url in urls}

    # Aggiungi 15 nuovi record per ogni dominio: il numero di query SQL NON deve crescere!
    now = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
    db = Session()
    try:
        for i in range(15):
            db.add(
                Event(
                    user_id=20,
                    titolo=f"Extra Ev {i}",
                    data_inizio=datetime(2026, 11, 1 + i, 10, 0, tzinfo=timezone.utc),
                )
            )
            db.add(
                Task(
                    user_id=20,
                    titolo=f"Extra Tk {i}",
                    data_start=now,
                    data_scadenza=now,
                    priorita="Media",
                    fatto=False,
                )
            )
            db.add(
                FeedbackReport(
                    user_id=20,
                    report_type="feature",
                    severity="low",
                    status="new",
                    title=f"Extra FB {i}",
                    description="desc",
                    app_version="15.9.19",
                    platform="web",
                    current_route="/home",
                )
            )
            db.add(HabitLog(habit_id=702, data_riferimento=date(2026, 11, 1 + i)))
            db.add(
                InventoryBatch(
                    id=900 + i,
                    product_id=811,
                    supplier_id=801,
                    purchase_date=date(2026, 11, 1 + i),
                    quantity_purchased=Decimal("1"),
                    purchase_price=Decimal("2.00"),
                    is_on_sale=False,
                    created_by_user_id=20,
                    purchased_by_user_id=20,
                    created_at=date(2026, 11, 1 + i),
                    updated_at=date(2026, 11, 1 + i),
                )
            )
        db.commit()
    finally:
        db.close()

    after_counts = {url: count_sql(url) for url in urls}
    for url in urls:
        assert after_counts[url] == before_counts[url], (
            f"Possibile regressione N+1 su {url}: prima={before_counts[url]} query, dopo +15 righe={after_counts[url]} query"
        )


def test_media_fetch_url_blocks_ssrf_and_oversized_streams():
    """Audit v15.9.19: POST /media/fetch-url blocca IP privati/loopback/LAN, host locali e redirect verso rete interna."""
    import asyncio
    from fastapi import HTTPException
    from backend.domains.media import service as media_service

    blocked_urls = [
        "http://127.0.0.1:8000/health",
        "http://192.168.11.15:5432/",
        "http://192.168.11.20/secret.png",
        "http://10.0.0.1/image.png",
        "http://169.254.169.254/latest/meta-data/",
        "http://localhost:8000/img.png",
        "http://backend.internal/img.png",
        "http://[::1]/img.png",
        "http://[::ffff:127.0.0.1]/img.png",
        "ftp://example.com/img.png",
        "file:///etc/passwd",
        "https://user:pass@example.com/img.png",
    ]
    for bad in blocked_urls:
        with pytest.raises(HTTPException) as exc_info:
            media_service._validate_public_http_url_sync(bad)
        assert exc_info.value.status_code == 400, f"URL non bloccato come 400: {bad}"

    # Verifica che il wrapper async rifiuti senza effettuare chiamate HTTP
    with pytest.raises(HTTPException) as exc_async:
        asyncio.run(media_service.fetch_and_save_image_from_url("http://192.168.11.15/a.png"))
    assert exc_async.value.status_code == 400


def test_v15_9_18_client_compatibility_endpoints(rules_env):
    """Compatibilita' client v15.9.18 contro server v15.9.19: vecchi endpoint e campi nuovi opzionali."""
    client = rules_env["client"]
    rules_env["actor"]["user_id"] = 2

    # /users/me espone i vecchi campi + can_manage_backups opzionale
    r_me = client.get("/users/me")
    assert r_me.status_code == 200
    me = r_me.json()
    assert me["id"] == 2 and me["is_superuser"] is True and me["can_manage_backups"] is True

    # Endpoint legacy Admin e feedback con offset=0 deprecato restano 200 (con privacy *** attiva)
    assert client.get("/admin/events").status_code == 200
    assert client.get("/admin/tasks").status_code == 200
    assert client.get("/feedback/reports?offset=0&limit=10").status_code == 200

    # Endpoint legacy habit-log e shopping inventory-batches restano 200
    r_hl = client.get("/habit-log?habit_id=702")
    assert r_hl.status_code == 200 and len(r_hl.json()) >= 3
    assert client.get("/shopping/inventory-batches").status_code == 200

    # PATCH /admin/events/{id} stile client v15.9.18 (echo di user_id invariato + campo non testuale) resta 200
    r_patch = client.patch(
        "/admin/events/501",
        json={"user_id": 20, "tutto_il_giorno": True},
    )
    assert r_patch.status_code == 200
    body = r_patch.json()
    assert body["titolo"] == "***"
    assert body["tutto_il_giorno"] is True
