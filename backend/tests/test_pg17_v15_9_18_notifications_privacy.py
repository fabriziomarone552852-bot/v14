"""
Test completi su PostgreSQL 17 (`test-smart`, transazione con rollback) per la v15.9.18 Commit C (`PRIV-001`):

Copertura completa della matrice a 6 profili:
- Proprietario (`owner`)
- Amico accettato (`friend`) + terzo amico comune (`mutual_friend`)
- Non-amico (`stranger`) + richiesta in sospeso (`pending_user`)
- Membro gruppo Spesa non-amico (`group_mate`)
- Utente bloccato (`blocked_user`, `status="blocked"`)
- Admin non-amico (`admin_user`, `is_superuser=True`)

Verifica:
1. Idratazione autorizzata e privacy delle notifiche push (task, eventi, liste spesa, recensioni private/non-private).
2. Allowlist stretta `POST /interactions` (tipi di sistema bloccati anche per Admin).
3. Messaggi effimeri (`TTL=0`): solo tra amici accettati, mittente non può leggere/bruciare/eliminare (`403`), già ricevuti leggibili anche dopo unfriend/blocco.
4. Rimozione dalla campanella (`DELETE /interactions/{id}` -> `dismissed_by_recipient_at`, sparisce da `all` e `unread_only=True`, commento resta sotto la recensione, compatibilità `v15.9.17`).
5. Eliminazione commento sotto recensione (`DELETE /interactions/comments/{id}` -> solo autore o proprietario recensione; elimina commento, notifica e tutte le `@menzioni` collegate, nuove e legacy).
6. Inviti incrocio liste Serie TV (`series_match` create/join) con controllo amici accettati, blocchi e proprietà `MediaList`.
7. Eccezioni garantite (notifiche gruppo Spesa tra non-amici, broadcast Admin) e invarianti (recensioni private Film/Serie TV e `user_series_progress`).
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.core.models import import_all_models

import_all_models()

from backend.core import deps
from backend.core.deps import create_access_token
from backend.domains.events.models import Event
from backend.domains.notifications import push_service
from backend.domains.notifications import service as notif_service
from backend.domains.notifications.hydration import hydrate_interactions_batch
from backend.domains.notifications.models import Interaction
from backend.domains.notifications.schemas import SystemBroadcastCreate
from backend.domains.shopping import service as shopping_service
from backend.domains.shopping.models.groups import ShoppingGroup, ShoppingGroupMember
from backend.domains.shopping.models.lists import ShoppingList
from backend.domains.shopping.schemas import ShoppingListCreate
from backend.domains.social.models import Friendship
from backend.domains.tasks.models import Task
from backend.domains.trackers import service as trackers_service
from backend.domains.trackers.book_models import BookCatalog, UserBookLog
from backend.domains.trackers.comments_loader import load_review_comments_map
from backend.domains.trackers.models import (
    MediaList,
    TMDBEpisode,
    TMDBMovie,
    TMDBSeries,
    UserEpisodeLog,
    UserMovieLog,
    UserMovieTracking,
    UserSeasonLog,
    UserSeriesLog,
    UserSeriesTracking,
)
from backend.domains.users.models import User
from backend.main import app
from backend.scripts.stress_env_guard import assert_test_smart_only

_ENV_TEST_PATH = Path(__file__).resolve().parents[1] / ".env.test"


def _get_test_smart_url() -> str | None:
    cfg = dotenv_values(_ENV_TEST_PATH) if _ENV_TEST_PATH.exists() else {}
    url = os.environ.get("TEST_SMART_DATABASE_URL") or cfg.get("DATABASE_URL")
    if url and str(url).startswith("postgresql"):
        return str(url)
    return None


@pytest.fixture()
def pg_ctx(monkeypatch: pytest.MonkeyPatch):
    url = _get_test_smart_url()
    if not url:
        pytest.skip("PostgreSQL 17 test-smart non configurato")
    monkeypatch.setenv("APP_ENV", "test")

    eng = create_engine(url, pool_pre_ping=True)
    conn = eng.connect()
    outer_tx = conn.begin()
    db = Session(bind=conn, join_transaction_mode="create_savepoint")
    assert_test_smart_only(db)

    def _override_get_db():
        yield db

    def _override_load_user(payload: dict) -> User:
        return deps._get_user_from_payload(payload, db)

    app.dependency_overrides[deps.get_db] = _override_get_db
    monkeypatch.setattr(deps, "_load_detached_user_from_payload", _override_load_user)

    # Cattura tutte le notifiche push che verrebbero spedite ai telefoni
    captured_pushes: List[Dict[str, object]] = []

    def _fake_notify_users_async(
        _db: Session,
        user_ids: List[int],
        title: str,
        body: str,
        channel_id: str = push_service.CHANNEL_GENERAL,
        data: Dict[str, str] | None = None,
    ) -> None:
        captured_pushes.append(
            {
                "user_ids": list(user_ids),
                "title": title,
                "body": body,
                "channel_id": channel_id,
                "data": dict(data or {}),
            }
        )

    monkeypatch.setattr(push_service, "notify_users_async", _fake_notify_users_async)

    tag = uuid.uuid4().hex[:8]
    owner = User(username=f"p18_own_{tag}", email=f"own_{tag}@test.local", password_hash="x", is_superuser=False)
    friend = User(username=f"p18_frd_{tag}", email=f"frd_{tag}@test.local", password_hash="x", is_superuser=False)
    mutual = User(username=f"p18_mut_{tag}", email=f"mut_{tag}@test.local", password_hash="x", is_superuser=False)
    stranger = User(username=f"p18_str_{tag}", email=f"str_{tag}@test.local", password_hash="x", is_superuser=False)
    pending = User(username=f"p18_pnd_{tag}", email=f"pnd_{tag}@test.local", password_hash="x", is_superuser=False)
    group_mate = User(username=f"p18_grp_{tag}", email=f"grp_{tag}@test.local", password_hash="x", is_superuser=False)
    blocked = User(username=f"p18_blk_{tag}", email=f"blk_{tag}@test.local", password_hash="x", is_superuser=False)
    admin = User(username=f"p18_adm_{tag}", email=f"adm_{tag}@test.local", password_hash="x", is_superuser=True)
    db.add_all([owner, friend, mutual, stranger, pending, group_mate, blocked, admin])
    db.flush()

    # Relazioni social:
    # - owner <-> friend (accepted)
    # - owner <-> mutual (accepted)
    # - friend <-> mutual (accepted)
    # - owner -> pending (pending)
    # - owner -> blocked (blocked)
    db.add_all(
        [
            Friendship(requester_id=owner.id, addressee_id=friend.id, status="accepted"),
            Friendship(requester_id=owner.id, addressee_id=mutual.id, status="accepted"),
            Friendship(requester_id=friend.id, addressee_id=mutual.id, status="accepted"),
            Friendship(requester_id=owner.id, addressee_id=pending.id, status="pending"),
            Friendship(requester_id=owner.id, addressee_id=blocked.id, status="blocked"),
        ]
    )
    db.flush()

    client = TestClient(app)

    def _auth_headers(user: User) -> Dict[str, str]:
        token = create_access_token(data={"sub": user.username, "uid": user.id, "scope": "app"})
        return {"Authorization": f"Bearer {token}"}

    try:
        yield {
            "db": db,
            "client": client,
            "headers": _auth_headers,
            "pushes": captured_pushes,
            "tag": tag,
            "owner": owner,
            "friend": friend,
            "mutual": mutual,
            "stranger": stranger,
            "pending": pending,
            "group_mate": group_mate,
            "blocked": blocked,
            "admin": admin,
        }
    finally:
        app.dependency_overrides.pop(deps.get_db, None)
        db.close()
        outer_tx.rollback()
        conn.close()
        eng.dispose()


def _pick_config_code_id(db: Session, code_type: str | None = None) -> int:
    from backend.domains.config.models import ConfigCode

    q = select(ConfigCode.id)
    if code_type:
        q = q.where(ConfigCode.tipo == code_type)
    cid = db.execute(q.limit(1)).scalar_one_or_none()
    if cid is None:
        cid = db.execute(select(ConfigCode.id).limit(1)).scalar_one()
    return int(cid)


def _create_sample_reviews(db: Session, owner: User, tag: str) -> Dict[str, int]:
    now = datetime.now(timezone.utc)
    base_tmdb = 900_000_000 + (int(tag[:6], 16) % 90_000_000)

    series = TMDBSeries(tmdb_id=base_tmdb, title=f"Serie Segreta {tag}")
    movie = TMDBMovie(tmdb_id=base_tmdb + 1, title=f"Film Segreto {tag}")
    book = BookCatalog(title=f"Libro Segreto {tag}", authors_text="Autore Test")
    db.add_all([series, movie, book])
    db.flush()

    ep = TMDBEpisode(
        series_tmdb_id=series.tmdb_id,
        season_number=1,
        episode_number=1,
        title="Episodio Uno",
    )
    s_track = UserSeriesTracking(user_id=owner.id, series_tmdb_id=series.tmdb_id, status="watched")
    m_track = UserMovieTracking(user_id=owner.id, movie_tmdb_id=movie.tmdb_id, status="watched")
    db.add_all([ep, s_track, m_track])
    db.flush()

    s_pub = UserSeriesLog(
        user_id=owner.id,
        series_tmdb_id=series.tmdb_id,
        rating=8,
        notes="Bella serie!",
        review_visibility="friends_only",
        watched_at=now,
    )
    s_priv = UserSeriesLog(
        user_id=owner.id,
        series_tmdb_id=series.tmdb_id,
        rating=9,
        notes="Nota privata serie segreta",
        review_visibility="private",
        watched_at=now,
    )
    ep_pub = UserEpisodeLog(
        user_id=owner.id,
        episode_id=ep.id,
        rating=8,
        notes="Ottimo pilot",
        review_visibility="friends_only",
        watched_at=now,
    )
    sea_pub = UserSeasonLog(
        user_id=owner.id,
        series_tmdb_id=series.tmdb_id,
        season_number=1,
        rating=8,
        notes="Ottima stagione",
        review_visibility="friends_only",
        watched_at=now,
    )
    m_pub = UserMovieLog(
        user_id=owner.id,
        movie_tmdb_id=movie.tmdb_id,
        rating=9,
        notes="Capolavoro film",
        review_visibility="friends_only",
        watched_at=now,
    )
    m_priv = UserMovieLog(
        user_id=owner.id,
        movie_tmdb_id=movie.tmdb_id,
        rating=10,
        notes="Nota privata film segreta",
        review_visibility="private",
        watched_at=now,
    )
    b_pub = UserBookLog(
        user_id=owner.id,
        book_id=book.id,
        rating=8,
        notes="Ottimo libro",
        review_visibility="friends_only",
    )
    db.add_all([s_pub, s_priv, ep_pub, sea_pub, m_pub, m_priv, b_pub])
    db.flush()

    return {
        "series_tmdb_id": series.tmdb_id,
        "movie_tmdb_id": movie.tmdb_id,
        "series_public": s_pub.id,
        "series_private": s_priv.id,
        "episode_public": ep_pub.id,
        "season_public": sea_pub.id,
        "movie_public": m_pub.id,
        "movie_private": m_priv.id,
        "book_public": b_pub.id,
    }


def test_post_interactions_system_types_blocked_for_all_users_including_admin(pg_ctx) -> None:
    client = pg_ctx["client"]
    headers = pg_ctx["headers"]
    owner = pg_ctx["owner"]
    friend = pg_ctx["friend"]
    admin = pg_ctx["admin"]

    forbidden_types = [
        "SYSTEM_ALERT",
        "TASK_REMINDER",
        "EVENT_REMINDER",
        "TIME_CAPSULE_UNLOCKED",
        "SHOPPING_GROUP_INVITE",
        "SHOPPING_GROUP_NEW_LIST",
        "FRIEND_REQUEST",
        "FRIEND_ACCEPTED",
        "SERIES_REVIEW_MENTION",
        "MOVIE_REVIEW_MENTION",
        "BOOK_REVIEW_MENTION",
        "UNKNOWN_CUSTOM_TYPE",
    ]
    for itype in forbidden_types:
        r_user = client.post(
            "/interactions",
            headers=headers(owner),
            json={"interaction_type": itype, "recipient_id": friend.id, "content": "Spoofed"},
        )
        assert r_user.status_code == 403, f"Tipo {itype} non bloccato per utente normale"
        assert "sistema" in r_user.json()["detail"].lower()

        r_admin = client.post(
            "/interactions",
            headers=headers(admin),
            json={"interaction_type": itype, "recipient_id": owner.id, "content": "Spoofed Admin"},
        )
        assert r_admin.status_code == 403, f"Tipo {itype} non bloccato per Admin su POST /interactions"


def test_ephemeral_messages_6_profiles_sender_lock_burn_and_unfriend_readability(pg_ctx) -> None:
    db = pg_ctx["db"]
    client = pg_ctx["client"]
    headers = pg_ctx["headers"]
    pushes = pg_ctx["pushes"]
    owner = pg_ctx["owner"]
    friend = pg_ctx["friend"]
    stranger = pg_ctx["stranger"]
    pending = pg_ctx["pending"]
    group_mate = pg_ctx["group_mate"]
    blocked = pg_ctx["blocked"]
    admin = pg_ctx["admin"]

    # Non-amici, pending, bloccati, membro gruppo non-amico e Admin non-amico -> tutti 403
    for target in (stranger, pending, group_mate, blocked):
        res = client.post(
            "/interactions",
            headers=headers(owner),
            json={"interaction_type": "EPHEMERAL_MSG", "recipient_id": target.id, "content": "Ciao"},
        )
        assert res.status_code == 403, f"Invio verso {target.username} doveva essere 403"
        assert "amici" in res.json()["detail"].lower()

    res_admin = client.post(
        "/interactions",
        headers=headers(admin),
        json={"interaction_type": "EPHEMERAL_MSG", "recipient_id": owner.id, "content": "Ciao da admin"},
    )
    assert res_admin.status_code == 403

    # Auto-invio -> 400
    res_self = client.post(
        "/interactions",
        headers=headers(owner),
        json={"interaction_type": "EPHEMERAL_MSG", "recipient_id": owner.id, "content": "A me stesso"},
    )
    assert res_self.status_code == 400

    # Invio ad amico accettato -> 201 + push senza esporre il testo segreto
    pushes.clear()
    secret_text = "Codice segreto effimero 9911"
    res_ok = client.post(
        "/interactions",
        headers=headers(owner),
        json={"interaction_type": "EPHEMERAL_MSG", "recipient_id": friend.id, "content": secret_text},
    )
    assert res_ok.status_code == 201
    msg_id = res_ok.json()["id"]
    assert len(pushes) == 1
    assert pushes[0]["user_ids"] == [friend.id]
    assert secret_text not in str(pushes[0]["body"])
    assert secret_text not in str(pushes[0]["title"])

    # Mittente NON può né leggere/consumare né eliminare la copia del destinatario
    assert client.get(f"/interactions/{msg_id}", headers=headers(owner)).status_code == 403
    assert client.delete(f"/interactions/{msg_id}", headers=headers(owner)).status_code == 403

    # Estraneo e Admin non vedono nulla (404)
    assert client.get(f"/interactions/{msg_id}", headers=headers(stranger)).status_code == 404
    assert client.delete(f"/interactions/{msg_id}", headers=headers(stranger)).status_code == 404
    assert client.get(f"/interactions/{msg_id}", headers=headers(admin)).status_code == 404

    # Il destinatario legge e brucia normalmente (TTL=0)
    res_read = client.get(f"/interactions/{msg_id}", headers=headers(friend))
    assert res_read.status_code == 200
    assert res_read.json()["content"] == secret_text
    assert res_read.json()["read_at"] is not None
    # Dopo la prima lettura è stato bruciato
    assert client.get(f"/interactions/{msg_id}", headers=headers(friend)).status_code == 404

    # Precisazione #4: se rimuovono l'amicizia o si bloccano DOPO l'invio,
    # il messaggio già ricevuto resta leggibile, i nuovi vengono rifiutati con 403.
    res_before_unfriend = client.post(
        "/interactions",
        headers=headers(owner),
        json={"interaction_type": "EPHEMERAL_MSG", "recipient_id": friend.id, "content": "Prima del blocco"},
    )
    assert res_before_unfriend.status_code == 201
    msg2_id = res_before_unfriend.json()["id"]

    fs = db.execute(
        select(Friendship).where(
            Friendship.requester_id == owner.id,
            Friendship.addressee_id == friend.id,
        )
    ).scalar_one()
    fs.status = "blocked"
    db.flush()

    # Nuovo messaggio rifiutato con messaggio chiaro
    res_after_block = client.post(
        "/interactions",
        headers=headers(owner),
        json={"interaction_type": "EPHEMERAL_MSG", "recipient_id": friend.id, "content": "Dopo il blocco"},
    )
    assert res_after_block.status_code == 403

    # Il messaggio già ricevuto appare ancora in inbox ed è leggibile dal destinatario
    inbox_friend = client.get("/interactions", headers=headers(friend))
    assert inbox_friend.status_code == 200
    assert any(item["id"] == msg2_id for item in inbox_friend.json())

    res_read2 = client.get(f"/interactions/{msg2_id}", headers=headers(friend))
    assert res_read2.status_code == 200
    assert res_read2.json()["content"] == "Prima del blocco"


def test_review_comments_mentions_bell_dismiss_vs_comment_delete_and_legacy_compat(pg_ctx) -> None:
    db = pg_ctx["db"]
    client = pg_ctx["client"]
    headers = pg_ctx["headers"]
    pushes = pg_ctx["pushes"]
    owner = pg_ctx["owner"]
    friend = pg_ctx["friend"]
    mutual = pg_ctx["mutual"]
    stranger = pg_ctx["stranger"]
    pending = pg_ctx["pending"]
    group_mate = pg_ctx["group_mate"]
    blocked = pg_ctx["blocked"]
    admin = pg_ctx["admin"]

    reviews = _create_sample_reviews(db, owner, pg_ctx["tag"])

    # 1. Non-amici, pending, bloccati, membro gruppo non-amico e Admin non-amico NON possono commentare
    for actor in (stranger, pending, group_mate, blocked, admin):
        res = client.post(
            "/interactions",
            headers=headers(actor),
            json={
                "interaction_type": "MOVIE_REVIEW_COMMENT",
                "recipient_id": owner.id,
                "reference_id": reviews["movie_public"],
                "content": "Commento non autorizzato",
            },
        )
        assert res.status_code == 403, f"{actor.username} non doveva poter commentare"

    # 2. Amico NON può commentare una recensione privata (Film e Serie)
    for itype, ref_key in (
        ("MOVIE_REVIEW_COMMENT", "movie_private"),
        ("SERIES_REVIEW_COMMENT", "series_private"),
    ):
        res_priv = client.post(
            "/interactions",
            headers=headers(friend),
            json={
                "interaction_type": itype,
                "recipient_id": owner.id,
                "reference_id": reviews[ref_key],
                "content": "Provo su privata",
            },
        )
        assert res_priv.status_code == 403
        assert "privata" in res_priv.json()["detail"].lower()

    # 3. Proprietario commenta la propria recensione privata con @friend -> zero menzioni/push a friend
    pushes.clear()
    res_self_priv = client.post(
        "/interactions",
        headers=headers(owner),
        json={
            "interaction_type": "MOVIE_REVIEW_COMMENT",
            "recipient_id": owner.id,
            "reference_id": reviews["movie_private"],
            "content": f"Nota personale @{friend.username}",
        },
    )
    assert res_self_priv.status_code == 201
    assert pushes == []
    assert client.get("/interactions", headers=headers(friend)).json() == []

    # 4. Amico commenta su tutte le recensioni visibili + @menzioni selettive
    pushes.clear()
    comment_body = (
        f"Bellissimo! @{mutual.username} @{stranger.username} @{blocked.username} @{admin.username}"
    )
    res_comment = client.post(
        "/interactions",
        headers=headers(friend),
        json={
            "interaction_type": "MOVIE_REVIEW_COMMENT",
            "recipient_id": owner.id,
            "reference_id": reviews["movie_public"],
            "content": comment_body,
        },
    )
    assert res_comment.status_code == 201
    comment_id = res_comment.json()["id"]

    # Solo owner (commento) e mutual (menzione autorizzata) hanno ricevuto notifica e push!
    owner_inbox = client.get("/interactions", headers=headers(owner)).json()
    mutual_inbox = client.get("/interactions", headers=headers(mutual)).json()
    assert any(n["id"] == comment_id for n in owner_inbox)
    assert any(
        n["interaction_type"] == "MOVIE_REVIEW_MENTION" and n["reference_id"] == reviews["movie_public"]
        for n in mutual_inbox
    )
    for unauthorized in (stranger, blocked, admin, pending, group_mate):
        assert client.get("/interactions", headers=headers(unauthorized)).json() == []

    push_recipients = {uid for p in pushes for uid in p["user_ids"]}
    assert push_recipients == {owner.id, mutual.id}

    # 5. Precisazione #1 & client v15.9.17: DELETE /interactions/{id} dalla campanella
    # - Mittente non può eliminare dalla campanella del destinatario (403)
    assert client.delete(f"/interactions/{comment_id}", headers=headers(friend)).status_code == 403

    # - Destinatario (owner) rimuove dalla campanella (204)
    res_dismiss = client.delete(f"/interactions/{comment_id}", headers=headers(owner))
    assert res_dismiss.status_code == 204

    # - Non compare più né in `all` né in `unread_only=true` (nemmeno dopo nuova chiamata / altro device)
    assert all(n["id"] != comment_id for n in client.get("/interactions", headers=headers(owner)).json())
    assert all(
        n["id"] != comment_id
        for n in client.get("/interactions?unread_only=true", headers=headers(owner)).json()
    )
    # - Ma il commento sotto la recensione RESTA visibile!
    comments_after_dismiss = load_review_comments_map(
        db, "MOVIE_REVIEW_COMMENT", [reviews["movie_public"]]
    )
    assert any(c["id"] == comment_id for c in comments_after_dismiss[reviews["movie_public"]])

    # 6. Precisazione #2: DELETE /interactions/comments/{id} (cestino sotto la recensione)
    # - Terzo amico (mutual) -> 403; estraneo e Admin -> 404
    assert client.delete(f"/interactions/comments/{comment_id}", headers=headers(mutual)).status_code == 403
    assert client.delete(f"/interactions/comments/{comment_id}", headers=headers(stranger)).status_code == 404
    assert client.delete(f"/interactions/comments/{comment_id}", headers=headers(admin)).status_code == 404

    # - Autore del commento (friend) elimina definitivamente -> 204; sparisce commento + menzione di mutual!
    res_del_author = client.delete(f"/interactions/comments/{comment_id}", headers=headers(friend))
    assert res_del_author.status_code == 204
    comments_after_del = load_review_comments_map(
        db, "MOVIE_REVIEW_COMMENT", [reviews["movie_public"]]
    )
    assert all(c["id"] != comment_id for c in comments_after_del.get(reviews["movie_public"], []))
    assert all(
        n["interaction_type"] != "MOVIE_REVIEW_MENTION"
        for n in client.get("/interactions", headers=headers(mutual)).json()
    )

    # 7. Proprietario della recensione elimina un commento scritto da un amico (anche con menzione legacy parent_id=NULL)
    res_series_c = client.post(
        "/interactions",
        headers=headers(friend),
        json={
            "interaction_type": "SERIES_REVIEW_COMMENT",
            "recipient_id": owner.id,
            "reference_id": reviews["series_public"],
            "content": f"Gran serie @{mutual.username}",
        },
    )
    assert res_series_c.status_code == 201
    sc_id = res_series_c.json()["id"]

    # Simula menzione legacy con parent_interaction_id = NULL
    db.query(Interaction).filter(Interaction.parent_interaction_id == sc_id).update(
        {"parent_interaction_id": None}, synchronize_session=False
    )
    db.flush()

    res_owner_del = client.delete(f"/interactions/comments/{sc_id}", headers=headers(owner))
    assert res_owner_del.status_code == 204
    assert all(
        n["id"] != sc_id for n in client.get("/interactions", headers=headers(owner)).json()
    )
    assert all(
        n["interaction_type"] != "SERIES_REVIEW_MENTION"
        for n in client.get("/interactions", headers=headers(mutual)).json()
    )

    # 8. Verifica che anche Episode, Season e Book commenti funzionino per amici accettati
    for itype, ref_key in (
        ("EPISODE_REVIEW_COMMENT", "episode_public"),
        ("SEASON_REVIEW_COMMENT", "season_public"),
        ("BOOK_REVIEW_COMMENT", "book_public"),
    ):
        r = client.post(
            "/interactions",
            headers=headers(friend),
            json={
                "interaction_type": itype,
                "recipient_id": owner.id,
                "reference_id": reviews[ref_key],
                "content": f"Ottimo ({itype})",
            },
        )
        assert r.status_code == 201


def test_hydration_and_push_privacy_for_tasks_events_shopping_and_private_reviews(pg_ctx) -> None:
    db = pg_ctx["db"]
    pushes = pg_ctx["pushes"]
    owner = pg_ctx["owner"]
    friend = pg_ctx["friend"]
    stranger = pg_ctx["stranger"]
    group_mate = pg_ctx["group_mate"]
    admin = pg_ctx["admin"]
    tag = pg_ctx["tag"]
    now = datetime.now(timezone.utc)

    reviews = _create_sample_reviews(db, owner, tag)
    task = Task(titolo=f"Task Riservato {tag}", user_id=owner.id, data_scadenza=now)
    ev = Event(titolo=f"Visita Medica {tag}", user_id=owner.id, data_inizio=now, data_fine=now)
    db.add_all([task, ev])

    status_id = _pick_config_code_id(db)
    grp = ShoppingGroup(owner_id=owner.id, name=f"Casa {tag}", status_id=status_id)
    db.add(grp)
    db.flush()
    db.add(
        ShoppingGroupMember(
            group_id=grp.id,
            user_id=group_mate.id,
            role_id=status_id,
            added_by_user_id=owner.id,
        )
    )
    shared_list = ShoppingList(
        owner_id=owner.id,
        group_id=grp.id,
        visibility_id=status_id,
        status_id=status_id,
        name=f"Spesa Gruppo {tag}",
        is_completed=False,
    )
    personal_list = ShoppingList(
        owner_id=owner.id,
        group_id=None,
        visibility_id=status_id,
        status_id=status_id,
        name=f"Regalo Sorpresa {tag}",
        is_completed=False,
    )
    db.add_all([shared_list, personal_list])
    db.flush()

    # Simuliamo notifiche puntate a riferimenti altrui (es. dati legacy/manipolati)
    i_task = Interaction(
        interaction_type="TASK_REMINDER",
        recipient_id=stranger.id,
        reference_id=task.id,
        content=f"Promemoria: {task.titolo}",
        created_at=now,
    )
    i_event = Interaction(
        interaction_type="EVENT_REMINDER",
        recipient_id=friend.id,
        reference_id=ev.id,
        content=f"Evento: {ev.titolo}",
        created_at=now,
    )
    i_personal_list = Interaction(
        interaction_type="SHOPPING_GROUP_NEW_LIST",
        author_id=owner.id,
        recipient_id=stranger.id,
        reference_id=personal_list.id,
        content=f"Lista {personal_list.name}",
        created_at=now,
    )
    i_shared_list_mate = Interaction(
        interaction_type="SHOPPING_GROUP_NEW_LIST",
        author_id=owner.id,
        recipient_id=group_mate.id,
        reference_id=shared_list.id,
        content=f"Lista {shared_list.name}",
        created_at=now,
    )
    i_shared_list_stranger = Interaction(
        interaction_type="SHOPPING_GROUP_NEW_LIST",
        author_id=owner.id,
        recipient_id=stranger.id,
        reference_id=shared_list.id,
        content=f"Lista {shared_list.name}",
        created_at=now,
    )
    i_priv_review = Interaction(
        interaction_type="MOVIE_REVIEW_COMMENT",
        author_id=owner.id,
        recipient_id=friend.id,
        reference_id=reviews["movie_private"],
        content="Commento privato",
        created_at=now,
    )
    db.add_all(
        [
            i_task,
            i_event,
            i_personal_list,
            i_shared_list_mate,
            i_shared_list_stranger,
            i_priv_review,
        ]
    )
    db.flush()

    # Idratazione per ciascun destinatario NON autorizzato -> context_title deve essere None!
    assert hydrate_interactions_batch(db, [i_task], viewer_user_id=stranger.id)[0].context_title is None
    assert hydrate_interactions_batch(db, [i_task], viewer_user_id=admin.id)[0].context_title is None
    assert hydrate_interactions_batch(db, [i_event], viewer_user_id=friend.id)[0].context_title is None
    assert (
        hydrate_interactions_batch(db, [i_personal_list], viewer_user_id=stranger.id)[0].context_title
        is None
    )
    assert (
        hydrate_interactions_batch(db, [i_shared_list_stranger], viewer_user_id=stranger.id)[
            0
        ].context_title
        is None
    )
    h_priv = hydrate_interactions_batch(db, [i_priv_review], viewer_user_id=friend.id)[0]
    assert h_priv.context_title is None
    assert h_priv.movie_tmdb_id is None

    # Push privacy (Precisazione #6): nessuna push viene spedita per riferimenti non autorizzati!
    pushes.clear()
    for unauth_int, viewer_id in (
        (i_task, stranger.id),
        (i_event, friend.id),
        (i_personal_list, stranger.id),
        (i_shared_list_stranger, stranger.id),
        (i_priv_review, friend.id),
    ):
        h = hydrate_interactions_batch(db, [unauth_int], viewer_user_id=viewer_id)[0]
        push_service.notify_interaction_async(db, h)
    assert pushes == [], f"Push non autorizzate spedite: {pushes}"

    # Proprietario del task e membro non-amico del gruppo spesa VEDONO il titolo e ricevono push!
    h_owner_task = hydrate_interactions_batch(db, [i_task], viewer_user_id=owner.id)[0]
    assert h_owner_task.context_title == task.titolo

    h_mate_list = hydrate_interactions_batch(db, [i_shared_list_mate], viewer_user_id=group_mate.id)[0]
    assert h_mate_list.context_title == shared_list.name
    push_service.notify_interaction_async(db, h_mate_list)
    assert len(pushes) == 1
    assert pushes[0]["user_ids"] == [group_mate.id]


def test_series_match_invites_and_exceptions_and_invariants(pg_ctx) -> None:
    db = pg_ctx["db"]
    client = pg_ctx["client"]
    headers = pg_ctx["headers"]
    owner = pg_ctx["owner"]
    friend = pg_ctx["friend"]
    stranger = pg_ctx["stranger"]
    pending = pg_ctx["pending"]
    blocked = pg_ctx["blocked"]
    group_mate = pg_ctx["group_mate"]
    admin = pg_ctx["admin"]
    tag = pg_ctx["tag"]

    # Lista media di stranger (owner non deve poterla usare)
    stranger_list = MediaList(user_id=stranger.id, name=f"Lista Altrui {tag}", visibility="private")
    owner_list = MediaList(user_id=owner.id, name=f"Mia Lista {tag}", visibility="friends_only")
    db.add_all([stranger_list, owner_list])
    db.flush()

    # Invito verso non-amico, pending, blocked, admin non-amico -> 403
    for target in (stranger, pending, blocked, group_mate, admin):
        res = client.post(
            "/trackers/series/match/create",
            headers=headers(owner),
            json={"friend_ids": [target.id], "media_list_id": None, "use_entire_catalog": True},
        )
        assert res.status_code == 403

    # Auto-invito -> 400
    assert (
        client.post(
            "/trackers/series/match/create",
            headers=headers(owner),
            json={"friend_ids": [owner.id], "media_list_id": None, "use_entire_catalog": True},
        ).status_code
        == 400
    )

    # Lista media altrui -> 404
    assert (
        client.post(
            "/trackers/series/match/create",
            headers=headers(owner),
            json={"friend_ids": [friend.id], "media_list_id": stranger_list.id, "use_entire_catalog": False},
        ).status_code
        == 404
    )

    # Invito legittimo verso amico accettato -> 200 + notifica con username (non ID numerico)
    res_ok = client.post(
        "/trackers/series/match/create",
        headers=headers(owner),
        json={"friend_ids": [friend.id], "media_list_id": owner_list.id, "use_entire_catalog": False},
    )
    assert res_ok.status_code == 200
    session_id = res_ok.json()["id"]
    friend_notifs = client.get("/interactions", headers=headers(friend)).json()
    invite_notif = next(
        (n for n in friend_notifs if n["reference_id"] == session_id and n["interaction_type"] == "SYSTEM_ALERT"),
        None,
    )
    assert invite_notif is not None
    assert owner.username in invite_notif["content"]

    # Join con lista altrui -> 404
    assert (
        client.post(
            f"/trackers/series/match/{session_id}/join",
            headers=headers(friend),
            json={"media_list_id": stranger_list.id, "use_entire_catalog": False},
        ).status_code
        == 404
    )

    # Join valido completa la sessione
    res_join = client.post(
        f"/trackers/series/match/{session_id}/join",
        headers=headers(friend),
        json={"media_list_id": None, "use_entire_catalog": True},
    )
    assert res_join.status_code == 200
    assert res_join.json()["status"] == "completed"

    # Join rifiutato (403) se nel frattempo la relazione è diventata 'blocked'
    res_s2 = client.post(
        "/trackers/series/match/create",
        headers=headers(owner),
        json={"friend_ids": [friend.id], "media_list_id": None, "use_entire_catalog": True},
    )
    assert res_s2.status_code == 200
    session2_id = res_s2.json()["id"]
    fs_of = db.execute(
        select(Friendship).where(
            Friendship.requester_id == owner.id,
            Friendship.addressee_id == friend.id,
        )
    ).scalar_one()
    fs_of.status = "blocked"
    db.flush()
    assert (
        client.post(
            f"/trackers/series/match/{session2_id}/join",
            headers=headers(friend),
            json={"media_list_id": None, "use_entire_catalog": True},
        ).status_code
        == 403
    )
    fs_of.status = "accepted"
    db.flush()

    # Eccezione #1: Gruppo Spesa tra non-amici crea notifica e la idrata correttamente
    status_id = _pick_config_code_id(db)
    grp = ShoppingGroup(owner_id=owner.id, name=f"Famiglia {tag}", status_id=status_id)
    db.add(grp)
    db.flush()
    db.add(
        ShoppingGroupMember(
            group_id=grp.id,
            user_id=group_mate.id,
            role_id=status_id,
            added_by_user_id=owner.id,
        )
    )
    db.flush()

    created_list = shopping_service.create_list(
        db,
        owner,
        ShoppingListCreate(name=f"Spesa Sabato {tag}", group_id=grp.id, visibility_id=status_id),
    )
    mate_inbox = client.get("/interactions", headers=headers(group_mate)).json()
    assert any(
        n["interaction_type"] == "SHOPPING_GROUP_NEW_LIST"
        and n["reference_id"] == created_list.id
        and n["context_title"] == created_list.name
        for n in mate_inbox
    )

    # Eccezione #2: Broadcast Admin arriva anche a utenti non amici
    notif_service.create_broadcast(
        db,
        admin,
        SystemBroadcastCreate(
            title=f"Avviso {tag}",
            message="Manutenzione programmata.",
            level="INFO",
            show_popup=False,
            send_inbox=True,
        ),
    )
    stranger_inbox = client.get("/interactions", headers=headers(stranger)).json()
    assert any(f"Avviso {tag}" in n["content"] for n in stranger_inbox)

    # INVARIATO: recensioni private di Film e Serie TV mostrano agli amici il voto, mai commento/note/tag
    reviews = _create_sample_reviews(db, owner, f"{tag}inv")
    res_series_fr = client.get(
        f"/trackers/series/{reviews['series_tmdb_id']}/friends-reviews",
        headers=headers(friend),
    )
    assert res_series_fr.status_code == 200
    priv_series_item = next(x for x in res_series_fr.json() if x["id"] == reviews["series_private"])
    assert priv_series_item["rating"] == 9
    assert priv_series_item["notes"] is None
    assert priv_series_item["comments"] == []
    assert priv_series_item["tags"] == []

    res_movie_fr = client.get(
        f"/trackers/movies/{reviews['movie_tmdb_id']}/friends-reviews",
        headers=headers(friend),
    )
    assert res_movie_fr.status_code == 200
    priv_movie_item = next(x for x in res_movie_fr.json() if x["id"] == reviews["movie_private"])
    assert priv_movie_item["rating"] == 10
    assert priv_movie_item["notes"] is None
    assert priv_movie_item["comments"] == []
    assert priv_movie_item["tags"] == []
