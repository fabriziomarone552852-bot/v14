"""
Test automatici INFRA-011 (`v15.9.17.1` solo-server):
- Helper operativo (`scripts/backup_ops_helper.py`): protezione `pre_v15_9_*` / `conserva_*`,
  guardia anomalia dimensione PRIMA della rotazione, rotazione 14/8/12, SMB mirror sicuro,
  upload/rotazione Google Drive via `rclone` SOLO nel Cestino (`--drive-use-trash=true`).
- Watchdog anti-silenzio > 48h (`backend/core/backup_watchdog.py`) in `Europe/Rome`
  (inverno CET e estate CEST) con deduplicazione `reminder_dispatches`.
- Completezza `.json.gz` (`backend/core/backup_manager.py`): inclusione `alembic_version`
  e colonne fisiche extra, blocco rotazione su anomalia, restore con FK auto-referenziali.
- Notifiche permanenti `SYSTEM_ALERT` per tutte le fasi (`notify_backup_failure.py`).
"""
from __future__ import annotations

import gzip
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import backend.main  # noqa: F401
from backend.core import backup_manager
from backend.core.backup_watchdog import (
    evaluate_backup_freshness,
    maybe_run_backup_staleness_check,
    reset_backup_watchdog_gate_for_tests,
)
from backend.core.database import Base
from backend.domains.notifications.models import Interaction
from backend.domains.tasks.models import Task
from backend.domains.users.models import User
from backend.scripts.notify_backup_failure import STAGE_TITLES, create_backup_failure_admin_alerts
from scripts import backup_ops_helper as helper


def _make_sqlite_session(tmp_path: Path):
    db_file = tmp_path / "test_bkp.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(bind=eng)
    return eng, Session


class TestBackupOpsHelper:
    def test_protected_filenames_never_rotated_or_deleted(self, tmp_path: Path):
        daily = tmp_path / "daily"
        daily.mkdir()

        # Crea 16 set gestiti (keep=14 -> devono restarne 14 e sparire i 2 più vecchi)
        for day in range(1, 17):
            ts = f"202612{day:02d}_003000"
            (daily / f"backup_vita_{ts}.dump").write_bytes(b"D" * 2048)
            (daily / f"backup_vita_{ts}.json.gz").write_bytes(b"J" * 2048)
            (daily / f"backup_vita_{ts}.sha256").write_text("abc", encoding="utf-8")

        # File protetti / manuali che NON devono MAI essere toccati
        protected = [
            "pre_v15_9_12_1.dump",
            "PRE_V15_9_14_backup.dump",
            "conserva_prima_migrazione.dump",
            "conserva_manuale.json.gz",
            "backup_manuale_esterno.dump",
        ]
        for fname in protected:
            (daily / fname).write_bytes(b"PROTECTED")

        removed = helper.rotate_local_managed(daily, keep=14)
        # 2 timestamp * 3 file = 6 file gestiti rimossi
        assert len(removed) == 6
        assert "backup_vita_20261201_003000.dump" in removed
        assert "backup_vita_20261202_003000.json.gz" in removed

        # Tutti i file protetti e i 14 timestamp più recenti sono ancora presenti
        for fname in protected:
            assert (daily / fname).is_file(), f"File protetto rimosso erroneamente: {fname}"
        remaining_dumps = sorted(p.name for p in daily.glob("backup_vita_*.dump"))
        assert len(remaining_dumps) == 14
        assert remaining_dumps[0] == "backup_vita_20261203_003000.dump"
        assert remaining_dumps[-1] == "backup_vita_20261216_003000.dump"

    def test_size_anomaly_guard_blocks_empty_or_shrunk_backup(self, tmp_path: Path):
        daily = tmp_path / "daily"
        daily.mkdir()

        prev = daily / "backup_vita_20261225_003000.dump"
        prev.write_bytes(b"X" * 100_000)

        # 1. File vuoto -> bloccato
        empty = daily / "backup_vita_20261226_003000.dump"
        empty.write_bytes(b"")
        ok, msg = helper.check_size_anomaly(daily, empty)
        assert not ok
        assert "vuoto" in msg.lower()

        # 2. File drasticamente più piccolo (< 50%: 20 KB vs 100 KB) -> bloccato
        tiny = daily / "backup_vita_20261226_003001.dump"
        tiny.write_bytes(b"X" * 20_000)
        ok, msg = helper.check_size_anomaly(daily, tiny)
        assert not ok
        assert "anomalia dimensione" in msg.lower()

        # 3. File normale (95 KB vs 100 KB) -> OK
        good = daily / "backup_vita_20261226_003002.dump"
        good.write_bytes(b"X" * 95_000)
        ok, msg = helper.check_size_anomaly(daily, good)
        assert ok

    def test_rclone_upload_verifies_and_uses_trash_only(self, tmp_path: Path):
        local_age = tmp_path / "vita_db_daily_20261226_003000.dump.age"
        local_age.write_bytes(b"A" * 4096)

        calls: list[list[str]] = []

        remote_listing = [
            {"Name": "vita_db_daily_20261226_003000.dump.age", "Size": 4096, "IsDir": False},
            {"Name": "vita_db_daily_20261225_003000.dump.age", "Size": 4090, "IsDir": False},
            {"Name": "vita_db_daily_20261224_003000.dump.age", "Size": 4080, "IsDir": False},
            {"Name": "pre_v15_9_12_1.dump.age", "Size": 5000, "IsDir": False},
            {"Name": "conserva_manuale.dump.age", "Size": 5000, "IsDir": False},
        ]

        def fake_run(cmd, capture_output=True, text=True, check=False):
            calls.append(list(cmd))
            if "lsjson" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(remote_listing), stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with patch("scripts.backup_remote_sync.subprocess.run", side_effect=fake_run):
            res = helper.rclone_upload_and_rotate(
                "rclone",
                "/opt/vita/rclone.conf",
                "vita_gdrive:Vita-Backups-Encrypted/daily",
                local_age,
                kind="db",
                freq="daily",
                keep=2,
            )

        assert res["uploaded"] == local_age.name
        assert res["trashed"] == ["vita_db_daily_20261224_003000.dump.age"]
        # Verifica che OGNI comando rclone usi --drive-use-trash=true e MAI purge / trash=false
        for cmd in calls:
            assert "--drive-use-trash=true" in cmd
            assert "--drive-use-trash=false" not in cmd
            assert "purge" not in cmd
        # Verifica che pre_v15_9_* e conserva_* non siano stati spostati nel cestino
        delete_cmds = [c for c in calls if "deletefile" in c]
        assert len(delete_cmds) == 1
        assert delete_cmds[0][-1].endswith("vita_db_daily_20261224_003000.dump.age")

    def test_rclone_aborts_before_rotation_if_upload_verification_fails(self, tmp_path: Path):
        local_age = tmp_path / "vita_db_daily_20261226_003000.dump.age"
        local_age.write_bytes(b"A" * 4096)

        calls: list[list[str]] = []

        def fake_run(cmd, capture_output=True, text=True, check=False):
            calls.append(list(cmd))
            if "lsjson" in cmd:
                # Dimensione remota troncata -> deve bloccare la rotazione!
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=json.dumps(
                        [
                            {"Name": local_age.name, "Size": 100, "IsDir": False},
                            {"Name": "vita_db_daily_20261224_003000.dump.age", "Size": 4000, "IsDir": False},
                        ]
                    ),
                    stderr="",
                )
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with patch("scripts.backup_remote_sync.subprocess.run", side_effect=fake_run):
            with pytest.raises(RuntimeError, match="Verifica post-upload Drive fallita"):
                helper.rclone_upload_and_rotate(
                    "rclone",
                    "/opt/vita/rclone.conf",
                    "vita_gdrive:Vita-Backups-Encrypted/daily",
                    local_age,
                    kind="db",
                    freq="daily",
                    keep=1,
                )

        assert not any("deletefile" in c for c in calls)

    def test_smb_sync_preserves_protected_files_and_skips_suspect(self, tmp_path: Path):
        local_dir = tmp_path / "daily"
        local_dir.mkdir()
        (local_dir / "backup_vita_20261226_003000.dump").write_bytes(b"B" * 200)
        (local_dir / "backup_vita_20261226_003001.dump.suspect").write_bytes(b"X")
        (local_dir / ".backup_status.json").write_text("{}", encoding="utf-8")

        remote_ls = "\n".join([
            "  .                                   D        0  Sat Dec 26 01:00:00 2026",
            "  ..                                  D        0  Sat Dec 26 01:00:00 2026",
            "  backup_vita_20261201_003000.dump    A      200  Tue Dec  1 01:00:00 2026",
            "  pre_v15_9_12_1.dump                 A     5000  Mon Dec 21 01:00:00 2026",
            "  conserva_storico.dump               A     5000  Mon Dec 21 01:00:00 2026",
        ])

        smb_cmds: list[str] = []

        def fake_smb(cmd, capture_output=True, text=True, check=False):
            joined = cmd[-1]
            smb_cmds.append(joined)
            if joined.endswith("; ls"):
                return subprocess.CompletedProcess(cmd, 0, stdout=remote_ls, stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with patch("scripts.backup_remote_sync.subprocess.run", side_effect=fake_smb):
            res = helper.sync_dir_to_smb(
                "/tmp/auth",
                "192.168.11.20",
                "445",
                "VitaBackups",
                local_dir,
                "vita/daily",
                mirror_managed_delete=True,
            )

        assert res["uploaded"] == 1
        assert res["deleted"] == 1
        ops_joined = "\n".join(smb_cmds)
        assert 'del "backup_vita_20261201_003000.dump"' in ops_joined
        assert "pre_v15_9_12_1.dump" not in ops_joined
        assert "conserva_storico.dump" not in ops_joined
        assert ".suspect" not in ops_joined
        assert ".backup_status.json" not in ops_joined


class TestBackupWatchdog48h:
    def test_watchdog_alerts_over_48h_and_deduplicates_per_day(self, tmp_path: Path):
        reset_backup_watchdog_gate_for_tests()
        eng, Session = _make_sqlite_session(tmp_path)
        backups_dir = tmp_path / "backups"
        (backups_dir / "daily").mkdir(parents=True)

        now_winter_rome_9am = datetime(2026, 12, 26, 8, 5, 0, tzinfo=timezone.utc)  # 09:05 CET
        stale_ts = (now_winter_rome_9am - timedelta(hours=55)).isoformat()
        fresh_ts = (now_winter_rome_9am - timedelta(hours=6)).isoformat()

        # Caso A: locale fresco, NAS fresco, Drive abilitato e fermo da 55h -> 1 alert mirato su Drive
        status_path = backups_dir / ".backup_status.json"
        status_path.write_text(
            json.dumps({
                "last_local_success_at": fresh_ts,
                "last_nas_success_at": fresh_ts,
                "offsite_enabled": True,
                "last_offsite_success_at": stale_ts,
            }),
            encoding="utf-8",
        )

        with Session() as db:
            admin = User(
                username="admin_test",
                email="admin@example.com",
                password_hash="x" * 60,
                is_superuser=True,
            )
            db.add(admin)
            db.commit()

            # Fuori finestra (08:55 CET = 07:55 UTC): non deve girare
            out_of_win = maybe_run_backup_staleness_check(
                db,
                now_utc=datetime(2026, 12, 26, 7, 55, 0, tzinfo=timezone.utc),
                backups_dir=backups_dir,
                force_enabled=True,
            )
            assert out_of_win is None

            # In finestra (09:05 CET): crea 1 SYSTEM_ALERT per l'admin
            with patch("backend.core.backup_watchdog.push_service.is_firebase_configured", return_value=False):
                res1 = maybe_run_backup_staleness_check(
                    db,
                    now_utc=now_winter_rome_9am,
                    backups_dir=backups_dir,
                    force_enabled=True,
                )
            assert res1 is not None
            assert res1["notified_admins"] == 1
            assert any("Google Drive" in i for i in res1["issues"])

            # Seconda chiamata nello stesso giorno -> deduplicata (0 nuovi alert)
            res2 = maybe_run_backup_staleness_check(
                db,
                now_utc=now_winter_rome_9am + timedelta(minutes=2),
                backups_dir=backups_dir,
                force_enabled=True,
            )
            assert res2 is None

            alerts = db.query(Interaction).filter(Interaction.interaction_type == "SYSTEM_ALERT").all()
            assert len(alerts) == 1
            assert alerts[0].read_at is None
            assert "48 ore" in (alerts[0].content or "")

        eng.dispose()

    def test_evaluate_freshness_healthy_vs_all_stale(self, tmp_path: Path):
        backups_dir = tmp_path / "backups"
        (backups_dir / "daily").mkdir(parents=True)
        now = datetime(2026, 7, 10, 7, 2, 0, tzinfo=timezone.utc)  # 09:02 CEST estate

        (backups_dir / ".backup_status.json").write_text(
            json.dumps({
                "last_local_success_at": (now - timedelta(hours=5)).isoformat(),
                "last_nas_success_at": (now - timedelta(hours=5)).isoformat(),
                "offsite_enabled": True,
                "last_offsite_success_at": (now - timedelta(hours=5)).isoformat(),
            }),
            encoding="utf-8",
        )
        assert evaluate_backup_freshness(backups_dir, now) == []

        # Tutto fermo da 60 ore
        old_iso = (now - timedelta(hours=60)).isoformat()
        (backups_dir / ".backup_status.json").write_text(
            json.dumps({
                "last_local_success_at": old_iso,
                "last_nas_success_at": old_iso,
                "offsite_enabled": True,
                "last_offsite_success_at": old_iso,
            }),
            encoding="utf-8",
        )
        issues = evaluate_backup_freshness(backups_dir, now)
        assert len(issues) == 3


class TestBackupManagerJsonCompletenessAndRestore:
    def test_json_backup_includes_non_orm_tables_and_columns_and_restores_self_fk(
        self, tmp_path: Path, monkeypatch
    ):
        eng, Session = _make_sqlite_session(tmp_path)
        monkeypatch.setattr(backup_manager, "BACKUPS_BASE_DIR", tmp_path / "backups")
        monkeypatch.setattr(backup_manager, "BACKUPS_SYSTEM_DIR", tmp_path / "backups" / "database")

        # Aggiungi tabella extra `alembic_version` (non in Base.metadata) e colonna extra su tasks
        with eng.begin() as conn:
            conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)"))
            conn.execute(text("INSERT INTO alembic_version (version_num) VALUES ('f4a5b6c7d8e9')"))

        with Session() as db:
            u = User(username="u1", email="u1@example.com", password_hash="x" * 60, is_superuser=True)
            db.add(u)
            db.flush()

            # Crea task padre + task figlio (self-referencing FK tasks.parent_id)
            parent_t = Task(user_id=u.id, titolo="Padre", fatto=False)
            db.add(parent_t)
            db.flush()
            child_t = Task(user_id=u.id, titolo="Figlio", fatto=False, parent_id=parent_t.id)
            db.add(child_t)
            db.commit()

            res = backup_manager.create_full_database_backup(db, note="Test mensile", subdir="monthly")
            assert res["category"] == "monthly"
            assert "alembic_version" in res["table_counts"]
            assert res["table_counts"]["alembic_version"] == 1

            # Verifica che il file contenga effettivamente alembic_version
            bkp_path = Path(res["path"])
            with gzip.open(bkp_path, "rt", encoding="utf-8") as fh:
                payload = json.load(fh)
            assert payload["data"]["alembic_version"] == [{"version_num": "f4a5b6c7d8e9"}]

            # Svuota tasks e ripristina dal .json.gz (verifica gestione self-FK parent_id!)
            db.execute(text("UPDATE tasks SET parent_id = NULL"))
            db.execute(text("DELETE FROM tasks"))
            db.commit()
            assert db.query(Task).count() == 0

            restore_res = backup_manager.restore_full_database_backup(db, res["filename"])
            assert restore_res["status"] == "success"
            restored_tasks = db.query(Task).order_by(Task.id.asc()).all()
            assert len(restored_tasks) == 2
            assert restored_tasks[1].parent_id == restored_tasks[0].id

            # Verifica lista backup include categoria monthly
            listed = backup_manager.list_database_backups()
            assert any(item["filename"] == res["filename"] and item["category"] == "monthly" for item in listed)

        eng.dispose()

    def test_notify_backup_failure_all_stages(self, tmp_path: Path):
        eng, Session = _make_sqlite_session(tmp_path)
        with Session() as db:
            db.add(User(username="su1", email="su1@example.com", password_hash="x" * 60, is_superuser=True))
            db.commit()
            with patch("backend.scripts.notify_backup_failure.push_service.is_firebase_configured", return_value=False):
                for st in STAGE_TITLES:
                    n = create_backup_failure_admin_alerts(db, freq="daily", reason=f"test {st}", stage=st)
                    assert n == 1
            total = db.query(Interaction).filter(Interaction.interaction_type == "SYSTEM_ALERT").count()
            assert total == len(STAGE_TITLES)
        eng.dispose()
