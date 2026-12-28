from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, or_, func, extract
from sqlalchemy.orm import Session, selectinload, with_loader_criteria

from backend.core.settings import get_settings
from backend.domains.bingo.models import BingoEntry
from backend.domains.bingo import repository as bingo_repo
from backend.domains.categories.models import UserCategory
from backend.domains.countdowns.models import Countdown
from backend.domains.events.models import Event
from backend.domains.events.recurrence import expand_events_for_range
from backend.domains.events.service import populate_category_name as populate_event_category_name
from backend.domains.habits.models import Habit, HabitLog, HabitPeriod
from backend.domains.planning.models import DailyEntry
from backend.domains.planning import repository as planning_repo
from backend.domains.shopping.models import ShoppingList, ShoppingListItem
from backend.domains.tasks.models import Task
from backend.domains.tasks import repository as tasks_repo
from backend.domains.tasks.service import populate_category_name as populate_task_category_name
from backend.domains.monthly_entries.models import MonthlyEntry
from backend.domains.monthly_entries.repository import list_entries as get_monthly_entries
from backend.domains.yearly_entries.models import YearlyEntry
from backend.domains.yearly_entries import repository as yearly_entries_repo

UTC = timezone.utc
_settings = get_settings()
DEFAULT_COMPLETED_TASK_LOOKBACK_DAYS = _settings.default_completed_task_lookback_days


@dataclass
class DaySyncBundle:
    categories: list[UserCategory] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)
    daily_entries: list[DailyEntry] = field(default_factory=list)
    countdowns: list[Countdown] = field(default_factory=list)
    habits: list[Habit] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    shopping_lists: list[ShoppingList] = field(default_factory=list)


@dataclass
class WeekSyncBundle:
    daily_entries: list[DailyEntry] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)


@dataclass
class MonthSyncBundle:
    daily_entries: list[DailyEntry] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    monthly_entries: list[MonthlyEntry] = field(default_factory=list)
    prev_monthly_entries: list[MonthlyEntry] = field(default_factory=list)


@dataclass
class MonthReviewBundle:
    habits: list[Habit] = field(default_factory=list)
    weekly_positive_events: list[DailyEntry] = field(default_factory=list)
    weekly_negative_events: list[DailyEntry] = field(default_factory=list)
    tasks_completed: int = 0
    tasks_total: int = 0


@dataclass
class YearSyncBundle:
    entries: list[YearlyEntry] = field(default_factory=list)
    bingo: list[BingoEntry] = field(default_factory=list)
    events: list = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)
    daily_entries: list[DailyEntry] = field(default_factory=list)
    habits: list[Habit] = field(default_factory=list)


def _recent_task_threshold(now_utc: datetime | None = None) -> datetime:
    return tasks_repo.recent_completed_task_cutoff_utc(
        DEFAULT_COMPLETED_TASK_LOOKBACK_DAYS, now_utc=now_utc
    )


def get_recent_tasks(db: Session, user_id: int) -> list[Task]:
    tasks = tasks_repo.list_active(db, user_id, DEFAULT_COMPLETED_TASK_LOOKBACK_DAYS)
    populate_task_category_name(tasks)
    return tasks


def get_expanded_events(db: Session, user_id: int, start_date: date, end_date: date) -> list:
    events = (
        db.query(Event)
        .filter(Event.user_id == user_id)
        .options(selectinload(Event.category))
        .order_by(Event.data_inizio.asc())
        .all()
    )
    populate_event_category_name(events)
    return expand_events_for_range(events, start_date, end_date)


def get_categories(db: Session, user_id: int) -> list[UserCategory]:
    return (
        db.query(UserCategory)
        .filter(UserCategory.user_id == user_id)
        .order_by(UserCategory.category_name.asc())
        .all()
    )


def get_daily_entries_for_day(db: Session, user_id: int, data_riferimento: date) -> list[DailyEntry]:
    return (
        db.query(DailyEntry)
        .filter(DailyEntry.user_id == user_id, DailyEntry.data_riferimento == data_riferimento)
        .order_by(DailyEntry.id.asc())
        .all()
    )


def get_daily_entries_for_range(db: Session, user_id: int, start_date: date, end_date: date) -> list[DailyEntry]:
    return (
        db.query(DailyEntry)
        .filter(
            DailyEntry.user_id == user_id,
            DailyEntry.data_riferimento >= start_date,
            DailyEntry.data_riferimento <= end_date,
        )
        .order_by(DailyEntry.data_riferimento.asc(), DailyEntry.id.asc())
        .all()
    )


def get_countdowns(db: Session, user_id: int) -> list[Countdown]:
    return (
        db.query(Countdown)
        .filter(Countdown.user_id == user_id)
        .order_by(Countdown.status.asc(), Countdown.target_date.asc(), Countdown.id.asc())
        .all()
    )


def get_habits_for_day(db: Session, user_id: int, data_riferimento: date) -> list[Habit]:
    return (
        db.query(Habit)
        .options(
            selectinload(Habit.periods),
            selectinload(Habit.logs),
            with_loader_criteria(HabitLog, HabitLog.data_riferimento == data_riferimento),
        )
        .filter(Habit.user_id == user_id)
        .join(HabitPeriod)
        .filter(HabitPeriod.data_inizio <= data_riferimento, or_(HabitPeriod.data_fine.is_(None), HabitPeriod.data_fine >= data_riferimento))
        .distinct()
        .order_by(Habit.id.desc())
        .all()
    )


def get_shopping_lists(db: Session, user_id: int) -> list[ShoppingList]:
    from backend.domains.shopping.models.catalog import ShoppingProduct, ShoppingProductBrand
    from backend.domains.shopping.models.inventory import InventoryBatch

    return (
        db.query(ShoppingList)
        .filter(
            ShoppingList.owner_id == user_id,
            ShoppingList.deleted_at.is_(None),
        )
        .options(
            selectinload(ShoppingList.group),
            selectinload(ShoppingList.items)
            .selectinload(ShoppingListItem.product)
            .selectinload(ShoppingProduct.product_brands)
            .selectinload(ShoppingProductBrand.brand),
            selectinload(ShoppingList.items).selectinload(ShoppingListItem.unit),
            selectinload(ShoppingList.items)
            .selectinload(ShoppingListItem.inventory_batches)
            .selectinload(InventoryBatch.supplier),
            selectinload(ShoppingList.items)
            .selectinload(ShoppingListItem.inventory_batches)
            .selectinload(InventoryBatch.brand),
            selectinload(ShoppingList.items).selectinload(ShoppingListItem.created_by_user),
            selectinload(ShoppingList.items).selectinload(ShoppingListItem.updated_by_user),
            with_loader_criteria(ShoppingListItem, ShoppingListItem.deleted_at.is_(None), include_aliases=True),
            with_loader_criteria(InventoryBatch, InventoryBatch.deleted_at.is_(None), include_aliases=True),
        )
        .order_by(ShoppingList.created_at.asc())
        .all()
    )


def build_day_bundle(db: Session, user_id: int, data_riferimento: date) -> DaySyncBundle:
    return DaySyncBundle(
        categories=get_categories(db, user_id),
        tasks=get_recent_tasks(db, user_id),
        daily_entries=get_daily_entries_for_day(db, user_id, data_riferimento),
        countdowns=get_countdowns(db, user_id),
        habits=get_habits_for_day(db, user_id, data_riferimento),
        events=get_expanded_events(db, user_id, data_riferimento, data_riferimento),
        shopping_lists=get_shopping_lists(db, user_id),
    )


def build_week_bundle(db: Session, user_id: int, start_date: date, end_date: date) -> WeekSyncBundle:
    return WeekSyncBundle(
        daily_entries=get_daily_entries_for_range(db, user_id, start_date, end_date),
        tasks=get_recent_tasks(db, user_id),
        events=get_expanded_events(db, user_id, start_date, end_date),
    )


def build_month_bundle(
    db: Session,
    user_id: int,
    start_date: date,
    end_date: date,
) -> MonthSyncBundle:
    target_date = start_date + timedelta(days=15)
    
    month_entries = get_monthly_entries(db, user_id, year=target_date.year, month=target_date.month)
    
    prev_target_date = target_date.replace(day=1) - timedelta(days=1)
    prev_month_entries = get_monthly_entries(db, user_id, year=prev_target_date.year, month=prev_target_date.month)

    return MonthSyncBundle(
        daily_entries=get_daily_entries_for_range(db, user_id, start_date, end_date),
        tasks=get_recent_tasks(db, user_id),
        events=get_expanded_events(db, user_id, start_date, end_date),
        monthly_entries=month_entries,
        prev_monthly_entries=prev_month_entries
    )


def build_month_review_bundle(
    db: Session,
    user_id: int,
    year: int,
    month: int,
) -> MonthReviewBundle:
    from calendar import monthrange
    first_day = date(year, month, 1)
    last_day = date(year, month, monthrange(year, month)[1])
    
    # Habits con tutti i log del mese
    habits = (
        db.query(Habit)
        .options(
            selectinload(Habit.periods),
            selectinload(Habit.logs.and_(HabitLog.data_riferimento >= first_day, HabitLog.data_riferimento <= last_day)),
        )
        .filter(Habit.user_id == user_id)
        .join(HabitPeriod)
        .filter(
            HabitPeriod.data_inizio <= last_day,
            or_(HabitPeriod.data_fine.is_(None), HabitPeriod.data_fine >= first_day)
        )
        .distinct()
        .order_by(Habit.id.desc())
        .all()
    )
    
    # Weekly EP/EN events dal daily_entries nel range del mese
    weekly_ep = (
        db.query(DailyEntry)
        .filter(
            DailyEntry.user_id == user_id,
            DailyEntry.data_riferimento >= first_day,
            DailyEntry.data_riferimento <= last_day,
            DailyEntry.tipo == 'EP',
        )
        .order_by(DailyEntry.data_riferimento.asc())
        .all()
    )
    
    weekly_en = (
        db.query(DailyEntry)
        .filter(
            DailyEntry.user_id == user_id,
            DailyEntry.data_riferimento >= first_day,
            DailyEntry.data_riferimento <= last_day,
            DailyEntry.tipo == 'EN',
        )
        .order_by(DailyEntry.data_riferimento.asc())
        .all()
    )
    
    # Task stats del mese
    start_dt = datetime(year, month, 1, 0, 0, 0, tzinfo=UTC)
    end_dt = datetime(year, month, last_day.day, 23, 59, 59, 999999, tzinfo=UTC)
    
    tasks_total = (
        db.query(func.count(Task.id))
        .filter(
            Task.user_id == user_id,
            Task.data_start >= start_dt,
            Task.data_start <= end_dt,
        )
        .scalar() or 0
    )
    
    tasks_completed = (
        db.query(func.count(Task.id))
        .filter(
            Task.user_id == user_id,
            Task.fatto.is_(True),
            Task.data_fatto >= start_dt,
            Task.data_fatto <= end_dt,
        )
        .scalar() or 0
    )
    
    return MonthReviewBundle(
        habits=habits,
        weekly_positive_events=weekly_ep,
        weekly_negative_events=weekly_en,
        tasks_completed=tasks_completed,
        tasks_total=tasks_total,
    )


def get_habits_for_range(
    db: Session,
    user_id: int,
    start_date: date,
    end_date: date,
) -> list[Habit]:
    """
    Carica tutte le abitudini dell'utente con i periodi e TUTTI i log nell'intervallo
    `[start_date, end_date]` (es. intero anno solare per la Vista/Review Anno, evitando
    troncamenti agli ultimi 30 giorni — Precisazione 10).
    """
    return (
        db.query(Habit)
        .options(
            selectinload(Habit.periods),
            selectinload(
                Habit.logs.and_(
                    HabitLog.data_riferimento >= start_date,
                    HabitLog.data_riferimento <= end_date,
                )
            ),
        )
        .filter(Habit.user_id == user_id)
        .order_by(Habit.id.desc())
        .all()
    )


def build_year_bundle(db: Session, user_id: int, year: int) -> YearSyncBundle:
    start_date = date(year, 1, 1)
    end_date = date(year, 12, 31)
    entries = yearly_entries_repo.list_entries(db, user_id=user_id, year=year)
    bingo_items = sorted(
        bingo_repo.list_entries(db, user_id=user_id, year=year),
        key=lambda b: (b.posizione if b.posizione is not None else b.id, b.id),
    )
    events = get_expanded_events(db, user_id, start_date, end_date)
    tasks = get_recent_tasks(db, user_id)
    pixel_entries = planning_repo.list_for_user(
        db=db,
        user_id=user_id,
        start_date=start_date,
        end_date=end_date,
        tipo="PX",
    )
    habits = get_habits_for_range(db, user_id, start_date, end_date)
    return YearSyncBundle(
        entries=entries,
        bingo=bingo_items,
        events=events,
        tasks=tasks,
        daily_entries=pixel_entries,
        habits=habits,
    )
