# Selezione ambiente + caricamento .env in base ad APP_ENV (nessuna scrittura su disco).
# DEVE stare in cima, prima di qualsiasi import che legga le variabili d'ambiente.
import backend.core.env as _env  # noqa: F401
from backend.core.models import import_all_models

import_all_models()

import asyncio
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from backend.core.models import ensure_database_schema_compat
from backend.core.settings import get_settings

from backend.domains.system_boot import router as system_boot_router
from backend.domains.system_boot.guards import system_boot_guard

# Router modulari standardizzati per ciascun dominio
from backend.domains.admin.router import router as admin_router
from backend.domains.analytics.router import router as analytics_router
from backend.domains.auth.router import router as auth_router
from backend.domains.catalogs.router import router as catalogs_router
from backend.domains.categories.router import router as categories_router
from backend.domains.countdowns.router import router as countdowns_router
from backend.domains.events.router import router as events_router
from backend.domains.feedback.router import router as feedback_router
from backend.domains.google_calendar.router import router as google_calendar_router
from backend.domains.habits.router import router as habits_router
from backend.domains.media.router import router as media_router
from backend.domains.monthly_entries.router import router as monthly_entries_router
from backend.domains.yearly_entries.router import router as yearly_entries_router
from backend.domains.bingo.router import router as bingo_router
from backend.domains.notifications.router import router as notifications_router
from backend.domains.planning.router import router as daily_entries_router
from backend.domains.shopping.router import router as shopping_router
from backend.domains.sync.router import router as sync_router
from backend.domains.tasks.router import router as tasks_router
from backend.domains.trackers.router import router as trackers_router
from backend.domains.trackers.movie_router import router as movies_router
from backend.domains.trackers.book_router import router as books_router
from backend.domains.users.router import router as users_router
from backend.domains.social.router import router as social_router
from backend.domains.weather.router import router as weather_router
from backend.domains.horoscope.router import router as horoscope_router
from backend.domains.time_capsules.router import router as time_capsules_router
from backend.domains.quotes.router import router as quotes_router


def ensure_shopping_seed_data() -> None:
    """Verifica e popola in modo automatico ed idempotente i dati seed della spesa all'avvio."""
    try:
        from backend.core.database import SessionLocal
        from backend.domains.users.models import User
        from backend.domains.shopping.service import (
            seed_default_shopping_suppliers_for_user,
            seed_default_shopping_products_for_user,
            seed_default_inventory_batches_for_user,
        )
        from backend.core.sequence_sync import sync_all_table_sequences

        db = SessionLocal()
        try:
            admin_user = (
                db.query(User)
                .filter(User.is_superuser == True, User.deleted_at.is_(None))
                .first()
            )
            if not admin_user:
                admin_user = db.query(User).filter(User.deleted_at.is_(None)).first()

            if admin_user:
                seed_default_shopping_suppliers_for_user(db, admin_user.id)
                seed_default_shopping_products_for_user(db, admin_user.id)
                seed_default_inventory_batches_for_user(db, admin_user.id)
                sync_all_table_sequences(db)
                db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception as exc:
        print(f"[STARTUP] Impossibile verificare auto-seed spesa: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from backend.domains.notifications.reminder_scheduler import reminder_scheduler_loop

    os.makedirs(get_settings().upload_dir, exist_ok=True)
    ensure_database_schema_compat()
    ensure_shopping_seed_data()
    scheduler_task = asyncio.create_task(reminder_scheduler_loop())
    try:
        yield
    finally:
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass


_docs_enabled = get_settings().docs_enabled
app = FastAPI(
    title="Vita API",
    version="4.0",
    lifespan=lifespan,
    docs_url="/docs" if _docs_enabled else None,
    redoc_url="/redoc" if _docs_enabled else None,
    openapi_url="/openapi.json" if _docs_enabled else None,
)

app.middleware("http")(system_boot_guard)

origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1024)

app.include_router(system_boot_router)
app.include_router(auth_router, prefix="/auth")
app.include_router(users_router, prefix="/users")
app.include_router(tasks_router)
app.include_router(events_router)
app.include_router(google_calendar_router)
app.include_router(google_calendar_router, prefix="/api/v1")
app.include_router(categories_router)
app.include_router(shopping_router)
app.include_router(analytics_router)
app.include_router(admin_router)
app.include_router(daily_entries_router)
app.include_router(countdowns_router)
app.include_router(habits_router)
app.include_router(sync_router)
app.include_router(catalogs_router)
app.include_router(monthly_entries_router)
app.include_router(yearly_entries_router)
app.include_router(bingo_router)
app.include_router(notifications_router)
app.include_router(media_router)
app.include_router(feedback_router)
app.include_router(trackers_router)
app.include_router(movies_router)
app.include_router(books_router)
app.include_router(social_router)
app.include_router(weather_router)
app.include_router(horoscope_router)
app.include_router(time_capsules_router)
app.include_router(quotes_router)

from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import ResponseValidationError
import traceback

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    with open("error_500.log", "a") as f:
        f.write(f"500 ERROR at {request.url}\n")
        f.write(traceback.format_exc())
        f.write("\n\n")
    return JSONResponse(status_code=500, content={"detail": "Internal Server Error from handler"})

@app.exception_handler(ResponseValidationError)
async def validation_exception_handler(request: Request, exc: ResponseValidationError):
    with open("error_500.log", "a") as f:
        f.write(f"VALIDATION ERROR at {request.url}\n")
        f.write(str(exc.errors()))
        f.write("\n\n")
    return JSONResponse(status_code=500, content={"detail": "Response Validation Error"})

class ImmutableUploadsStaticFiles(StaticFiles):
    """Serve uploaded immutable media files with long-lived HTTP caching."""

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


# Serving file statici caricati su disco con cache HTTP immutabile (nomi file univoci UUID+timestamp)
os.makedirs(get_settings().upload_dir, exist_ok=True)
app.mount(
    "/uploads",
    ImmutableUploadsStaticFiles(directory=get_settings().upload_dir),
    name="uploads",
)


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@app.get("/health", tags=["system"], include_in_schema=False)
def get_health_status():
    """Controllo di salute pubblico leggero per deploy/rollback Docker (nessun dettaglio interno esposto)."""
    from sqlalchemy import text as sa_text
    from backend.core.database import SessionLocal

    headers = {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"}
    db = SessionLocal()
    try:
        db.execute(sa_text("SELECT 1"))
        return JSONResponse(status_code=200, content={"status": "ok"}, headers=headers)
    except Exception:
        return JSONResponse(status_code=503, content={"status": "degraded"}, headers=headers)
    finally:
        db.close()


@app.get("/system/version", tags=["system"])
def get_system_version():
    """Restituisce le informazioni di versione correnti (fallback per APK e client)."""
    import json
    candidate_paths = [
        os.path.join(os.path.dirname(__file__), "..", "frontend", "public", "version.json"),
        os.path.join(os.getcwd(), "frontend", "public", "version.json"),
        os.path.join(os.getcwd(), "public", "version.json"),
    ]
    for p in candidate_paths:
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
    return {
        "version": "15.1.3",
        "driveUrl": "https://drive.google.com/drive/folders/1UrahhXpwuU4xPXjF1aT83LflnhIeEkPz?usp=sharing",
        "notes": "Nuova versione disponibile su Google Drive.",
    }

