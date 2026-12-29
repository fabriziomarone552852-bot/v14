"""
Central model registry for SQLAlchemy.

Importa esplicitamente tutti i modelli di dominio così che SQLAlchemy
possa risolvere correttamente relationship e mapper string-based.
"""
from __future__ import annotations
import logging

logger = logging.getLogger(__name__)


def import_all_models() -> None:
    import backend.core.external_cache_models  # noqa: F401
    import backend.domains.audit.models  # noqa: F401
    import backend.domains.bingo.models  # noqa: F401
    import backend.domains.categories.models  # noqa: F401
    import backend.domains.config.models  # noqa: F401
    import backend.domains.countdowns.models  # noqa: F401
    import backend.domains.events.models  # noqa: F401
    import backend.domains.feedback.models  # noqa: F401
    import backend.domains.google_calendar.models  # noqa: F401
    import backend.domains.habits.models  # noqa: F401
    import backend.domains.monthly_entries.models  # noqa: F401
    import backend.domains.notifications.models  # noqa: F401
    import backend.domains.planning.models  # noqa: F401
    import backend.domains.quotes.models  # noqa: F401
    import backend.domains.shopping.models  # noqa: F401
    import backend.domains.system_boot.models  # noqa: F401
    import backend.domains.tasks.models  # noqa: F401
    import backend.domains.time_capsules.models  # noqa: F401
    import backend.domains.trackers.models  # noqa: F401
    import backend.domains.trackers.book_work_models  # noqa: F401
    import backend.domains.trackers.book_saga_models  # noqa: F401
    import backend.domains.trackers.media_ownership_models  # noqa: F401
    import backend.domains.trackers.book_models  # noqa: F401
    import backend.domains.users.models  # noqa: F401
    import backend.domains.yearly_entries.models  # noqa: F401
    import backend.domains.social.models  # noqa: F401


def ensure_database_schema_compat() -> None:
    """Esegue controlli di compatibilità schema idempotenti all'avvio."""
    try:
        from backend.core.database import engine
        from sqlalchemy import text

        statements = [
            "ALTER TABLE shopping_suppliers ALTER COLUMN name DROP NOT NULL;",
            "ALTER TABLE shopping_suppliers DROP COLUMN IF EXISTS name;",
            "ALTER TABLE shopping_suppliers ADD COLUMN IF NOT EXISTS type_code INTEGER NOT NULL DEFAULT 1;",
            "CREATE INDEX IF NOT EXISTS ix_shopping_suppliers_type_code ON shopping_suppliers (type_code);",
            """
            CREATE TABLE IF NOT EXISTS shopping_product_brands (
                id SERIAL PRIMARY KEY,
                product_id INTEGER NOT NULL REFERENCES shopping_products(id) ON DELETE CASCADE,
                brand_id INTEGER NOT NULL REFERENCES shopping_suppliers(id) ON DELETE CASCADE,
                notes TEXT,
                created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMP WITH TIME ZONE,
                CONSTRAINT uq_shopping_product_brands UNIQUE (product_id, brand_id)
            );
            """,
            "CREATE INDEX IF NOT EXISTS ix_shopping_product_brands_product_id ON shopping_product_brands(product_id);",
            "CREATE INDEX IF NOT EXISTS ix_shopping_product_brands_brand_id ON shopping_product_brands(brand_id);",
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM information_schema.columns 
                    WHERE table_name = 'shopping_products' AND column_name = 'brand_id'
                ) THEN
                    INSERT INTO shopping_product_brands (product_id, brand_id, created_at)
                    SELECT id, brand_id, NOW()
                    FROM shopping_products
                    WHERE brand_id IS NOT NULL
                    ON CONFLICT DO NOTHING;
                END IF;
            END $$;
            """,
            "ALTER TABLE shopping_products DROP COLUMN IF EXISTS brand_id CASCADE;",
            """
            DO $$
            DECLARE
                rec RECORD;
                canonical_id INTEGER;
            BEGIN
                -- Deduplicazione e compattazione dei record multipli in shopping_products
                FOR rec IN (
                    SELECT name_normalized, MIN(id) AS min_id, ARRAY_AGG(id ORDER BY id) AS all_ids
                    FROM shopping_products
                    GROUP BY name_normalized
                    HAVING COUNT(*) > 1
                ) LOOP
                    canonical_id := rec.min_id;

                    -- 1. Unisci i brand collegati evitando duplicati (product_id, brand_id)
                    INSERT INTO shopping_product_brands (product_id, brand_id, notes, created_at, updated_at)
                    SELECT canonical_id, spb.brand_id, spb.notes, spb.created_at, spb.updated_at
                    FROM shopping_product_brands spb
                    WHERE spb.product_id = ANY(rec.all_ids)
                      AND spb.product_id != canonical_id
                    ON CONFLICT (product_id, brand_id) DO NOTHING;

                    -- Cancella i legami dei duplicati
                    DELETE FROM shopping_product_brands
                    WHERE product_id = ANY(rec.all_ids)
                      AND product_id != canonical_id;

                    -- 2. Riassegna shopping_list_items al canonical_id
                    UPDATE shopping_list_items
                    SET product_id = canonical_id
                    WHERE product_id = ANY(rec.all_ids)
                      AND product_id != canonical_id;

                    -- 3. Riassegna inventory_batch al canonical_id
                    UPDATE inventory_batch
                    SET product_id = canonical_id
                    WHERE product_id = ANY(rec.all_ids)
                      AND product_id != canonical_id;

                    -- 4. Elimina i record prodotto duplicati
                    DELETE FROM shopping_products
                    WHERE id = ANY(rec.all_ids)
                      AND id != canonical_id;
                END LOOP;
            END $$;
            """,
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_shopping_products_name_normalized ON shopping_products(name_normalized);",
            "ALTER TABLE inventory_batch ADD COLUMN IF NOT EXISTS brand_id BIGINT REFERENCES shopping_suppliers(id) ON DELETE SET NULL;",
            "CREATE INDEX IF NOT EXISTS ix_inventory_batch_brand_id ON inventory_batch (brand_id);",
            "UPDATE inventory_batch SET brand_id = 36 WHERE id = 96 AND product_id = 80 AND brand_id IS NULL;",
            "UPDATE inventory_batch SET brand_id = 38 WHERE id = 97 AND product_id = 80 AND brand_id IS NULL;",
            "ALTER TABLE events ADD COLUMN IF NOT EXISTS google_event_id VARCHAR(255);",
            "CREATE INDEX IF NOT EXISTS ix_events_google_event_id ON events (google_event_id);",
            """
            CREATE TABLE IF NOT EXISTS user_google_auth (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
                google_email VARCHAR(255),
                access_token TEXT NOT NULL,
                refresh_token TEXT,
                token_expiry TIMESTAMP WITH TIME ZONE,
                sync_enabled BOOLEAN NOT NULL DEFAULT TRUE,
                calendar_id VARCHAR(255) NOT NULL DEFAULT 'primary',
                created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMP WITH TIME ZONE
            );
            """,
            "CREATE INDEX IF NOT EXISTS ix_user_google_auth_user_id ON user_google_auth(user_id);",
            """
            CREATE TABLE IF NOT EXISTS feedback_reports (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                report_type VARCHAR(50) NOT NULL DEFAULT 'bug',
                severity VARCHAR(20) NOT NULL DEFAULT 'medium',
                title VARCHAR(200) NOT NULL,
                description TEXT NOT NULL,
                steps_to_reproduce TEXT,
                app_version VARCHAR(30) NOT NULL,
                platform VARCHAR(50) NOT NULL,
                current_route VARCHAR(255) NOT NULL,
                error_context TEXT,
                screenshot_url VARCHAR(500),
                status VARCHAR(20) NOT NULL DEFAULT 'new',
                admin_notes TEXT,
                created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMP WITH TIME ZONE,
                resolved_at TIMESTAMP WITH TIME ZONE
            );
            """,
            "CREATE INDEX IF NOT EXISTS ix_feedback_reports_user_id ON feedback_reports(user_id);",
            "CREATE INDEX IF NOT EXISTS ix_feedback_reports_status ON feedback_reports(status);",
            "CREATE INDEX IF NOT EXISTS ix_feedback_reports_created_at ON feedback_reports(created_at DESC);",
            "ALTER TABLE tv_user_episode_logs ADD COLUMN IF NOT EXISTS viewing_platform_id INTEGER REFERENCES tv_user_platforms(id) ON DELETE SET NULL;",
            "CREATE INDEX IF NOT EXISTS ix_tv_user_episode_logs_viewing_platform_id ON tv_user_episode_logs(viewing_platform_id);",
            "ALTER TABLE user_series_tracking ADD COLUMN IF NOT EXISTS is_rewatching BOOLEAN NOT NULL DEFAULT FALSE;",
            """
            CREATE TABLE IF NOT EXISTS system_broadcasts (
                id SERIAL PRIMARY KEY,
                title VARCHAR(200) NOT NULL,
                message TEXT NOT NULL,
                level VARCHAR(50) NOT NULL DEFAULT 'WARNING',
                show_popup BOOLEAN NOT NULL DEFAULT TRUE,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                expires_at TIMESTAMP WITH TIME ZONE,
                created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS ix_system_broadcasts_is_active ON system_broadcasts(is_active);",
            "ALTER TABLE tmdb_series ADD COLUMN IF NOT EXISTS credits_summary JSON;",
            "ALTER TABLE tmdb_movies ADD COLUMN IF NOT EXISTS credits_summary JSON;",
            """
            CREATE TABLE IF NOT EXISTS device_push_tokens (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                token VARCHAR(512) NOT NULL UNIQUE,
                platform VARCHAR(20) NOT NULL DEFAULT 'android',
                device_name VARCHAR(120),
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                last_used_at TIMESTAMP WITH TIME ZONE
            );
            """,
            "CREATE INDEX IF NOT EXISTS ix_device_push_tokens_user_id ON device_push_tokens(user_id);",
            "CREATE INDEX IF NOT EXISTS ix_device_push_tokens_is_active ON device_push_tokens(is_active);",
            "ALTER TABLE tasks ADD COLUMN IF NOT EXISTS reminders JSON;",
            "ALTER TABLE events ADD COLUMN IF NOT EXISTS reminders JSON;",
            """
            CREATE TABLE IF NOT EXISTS reminder_dispatches (
                id SERIAL PRIMARY KEY,
                entity_type VARCHAR(20) NOT NULL,
                entity_id INTEGER NOT NULL,
                occurrence_key VARCHAR(120) NOT NULL,
                target_at TIMESTAMP WITH TIME ZONE NOT NULL,
                sent_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                CONSTRAINT uq_reminder_dispatch_key UNIQUE (entity_type, entity_id, occurrence_key)
            );
            """,
            "CREATE INDEX IF NOT EXISTS ix_reminder_dispatches_entity_type ON reminder_dispatches(entity_type);",
            "CREATE INDEX IF NOT EXISTS ix_reminder_dispatches_entity_id ON reminder_dispatches(entity_id);",
            "ALTER TABLE time_capsules ADD COLUMN IF NOT EXISTS read_at TIMESTAMP WITH TIME ZONE;",
        ]

        for stmt in statements:
            try:
                with engine.begin() as conn:
                    conn.execute(text(stmt))
            except Exception as stmt_exc:
                logger.debug("Statement compat [%s...] skipped: %s", stmt[:30].strip(), stmt_exc)
    except Exception as exc:
        logger.debug("ensure_database_schema_compat skipped or failed: %s", exc)


__all__ = ["import_all_models", "ensure_database_schema_compat"]