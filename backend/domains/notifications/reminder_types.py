"""Tipi, validazione e calcolo scadenze per i promemoria multipli di Task ed Eventi."""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Any, List, Literal, Optional, Sequence
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta
from pydantic import Field, model_validator

from backend.core.schemas import StrictBaseModel

ROME_TZ = ZoneInfo("Europe/Rome")
DEFAULT_DAY_REMINDER_HOUR = 9
DEFAULT_DAY_REMINDER_MINUTE = 0
MAX_REMINDERS_PER_ITEM = 10

ReminderUnit = Literal["minutes", "hours", "days", "weeks", "months"]

_UNIT_WEIGHT_MINUTES: dict[str, int] = {
    "minutes": 1,
    "hours": 60,
    "days": 60 * 24,
    "weeks": 60 * 24 * 7,
    "months": 60 * 24 * 30,
}

_UNIT_LABELS_SINGULAR: dict[str, str] = {
    "minutes": "minuto",
    "hours": "ora",
    "days": "giorno",
    "weeks": "settimana",
    "months": "mese",
}

_UNIT_LABELS_PLURAL: dict[str, str] = {
    "minutes": "minuti",
    "hours": "ore",
    "days": "giorni",
    "weeks": "settimane",
    "months": "mesi",
}


class ReminderRule(StrictBaseModel):
    """Singola regola di promemoria relativa a un task o evento."""

    value: int = Field(..., ge=0, le=999)
    unit: ReminderUnit

    @model_validator(mode="after")
    def normalize_zero_offset(self) -> "ReminderRule":
        if self.value == 0:
            self.unit = "minutes"
        return self

    def sort_key(self) -> tuple[int, int, str]:
        return (self.value * _UNIT_WEIGHT_MINUTES.get(self.unit, 1), self.value, self.unit)

    def code(self) -> str:
        return f"{self.value}{self.unit[0] if self.unit != 'months' else 'mo'}"


def normalize_reminders(
    raw_list: Optional[Sequence[ReminderRule | dict[str, Any]]],
    *,
    allow_subday: bool = True,
    allow_zero: bool = True,
) -> Optional[List[dict[str, Any]]]:
    """
    Valida, filtra, deduplica e ordina una lista di promemoria.
    Restituisce None se vuota così da tenere pulito il JSON su DB.
    """
    if not raw_list:
        return None

    seen: set[tuple[int, str]] = set()
    rules: List[ReminderRule] = []

    for item in raw_list:
        rule = item if isinstance(item, ReminderRule) else ReminderRule.model_validate(item)
        if not allow_zero and rule.value == 0:
            continue
        if not allow_subday and rule.value > 0 and rule.unit in ("minutes", "hours"):
            continue
        key = (rule.value, rule.unit)
        if key in seen:
            continue
        seen.add(key)
        rules.append(rule)
        if len(rules) >= MAX_REMINDERS_PER_ITEM:
            break

    if not rules:
        return None

    rules.sort(key=lambda r: r.sort_key())
    return [{"value": r.value, "unit": r.unit} for r in rules]


def parse_reminder_rules(raw_list: Optional[Sequence[Any]]) -> List[ReminderRule]:
    """Converte in modo difensivo una lista JSON letta dal DB in oggetti ReminderRule."""
    if not raw_list or not isinstance(raw_list, list):
        return []
    parsed: List[ReminderRule] = []
    for item in raw_list:
        try:
            parsed.append(item if isinstance(item, ReminderRule) else ReminderRule.model_validate(item))
        except Exception:
            continue
    return parsed


def _subtract_rule(anchor_rome: datetime, rule: ReminderRule) -> datetime:
    if rule.value == 0:
        return anchor_rome
    if rule.unit == "minutes":
        return anchor_rome - relativedelta(minutes=rule.value)
    if rule.unit == "hours":
        return anchor_rome - relativedelta(hours=rule.value)
    if rule.unit == "days":
        return anchor_rome - relativedelta(days=rule.value)
    if rule.unit == "weeks":
        return anchor_rome - relativedelta(weeks=rule.value)
    if rule.unit == "months":
        return anchor_rome - relativedelta(months=rule.value)
    return anchor_rome


def compute_task_reminder_utc(data_scadenza: datetime, rule: ReminderRule) -> datetime:
    """Calcola l'istante UTC di invio per un task (riferimento 09:00 Europe/Rome)."""
    if data_scadenza.tzinfo is None:
        due_date: date = data_scadenza.date()
    else:
        due_date = data_scadenza.astimezone(ROME_TZ).date()

    anchor_rome = datetime.combine(
        due_date,
        time(DEFAULT_DAY_REMINDER_HOUR, DEFAULT_DAY_REMINDER_MINUTE),
        tzinfo=ROME_TZ,
    )
    trigger_rome = _subtract_rule(anchor_rome, rule)
    return trigger_rome.astimezone(timezone.utc)


def compute_event_reminder_utc(
    occurrence_wall_dt: datetime,
    rule: ReminderRule,
    *,
    tutto_il_giorno: bool,
) -> datetime:
    """
    Calcola l'istante UTC di invio per un evento o sua occorrenza.
    Nota: in Vita `Event.data_inizio` rappresenta l'orario locale wall-clock Europe/Rome.
    """
    naive_wall = occurrence_wall_dt.replace(tzinfo=None)
    if tutto_il_giorno:
        anchor_rome = datetime.combine(
            naive_wall.date(),
            time(DEFAULT_DAY_REMINDER_HOUR, DEFAULT_DAY_REMINDER_MINUTE),
            tzinfo=ROME_TZ,
        )
    else:
        anchor_rome = datetime(
            naive_wall.year,
            naive_wall.month,
            naive_wall.day,
            naive_wall.hour,
            naive_wall.minute,
            naive_wall.second,
            tzinfo=ROME_TZ,
        )

    trigger_rome = _subtract_rule(anchor_rome, rule)
    return trigger_rome.astimezone(timezone.utc)


def format_reminder_label(rule: ReminderRule, *, tutto_il_giorno: bool = False) -> str:
    """Restituisce un'etichetta leggibile in italiano per il promemoria."""
    if rule.value == 0:
        return "Il giorno stesso (09:00)" if tutto_il_giorno else "All'inizio"

    unit_label = (
        _UNIT_LABELS_SINGULAR.get(rule.unit, rule.unit)
        if rule.value == 1
        else _UNIT_LABELS_PLURAL.get(rule.unit, rule.unit)
    )
    return f"{rule.value} {unit_label} prima"
