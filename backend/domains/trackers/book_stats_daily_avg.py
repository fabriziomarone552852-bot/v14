"""
Motore puro (senza DB) per:
1) Media giornaliera pagine su giorni DISTINTI coperti (regole definitive Piano Rev. 3 / Blocco 5):
   - Sessioni con `pages_read > 0` (audiolibri esclusi) contano nel loro giorno reale.
   - Residui (da letture finite, tentativi abbandonati o abbandono aperto) entrano nella media
     SOLO se esistono `started_rome_date` esplicita E data di fine/abbandono precisa (`day`),
     distribuiti uniformemente sui giorni `[inizio, fine]` estremi inclusi.
   - Senza `started_rome_date`, il residuo NON entra nella media; le eventuali sessioni sì.
   - Un filtro `[filter_start, filter_end]` taglia esattamente giorni e quote proporzionali di pagine.
   - Giorni sovrapposti tra più letture contano una sola volta (unione di intervalli).
   - Se non ci sono dati sufficienti: `avg_pages_per_day = None` (mai `0`).
2) Calcolo streak (giorni consecutivi) da sole sessioni reali in `Europe/Rome` (audiolibri compresi),
   mantenendo valida la serie attuale fino a fine giornata italiana se oggi è ancora vuoto ma ieri è attivo.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from backend.domains.trackers.book_stats_schemas import BookDailyPagesAverageResponse


@dataclass(frozen=True, slots=True)
class DailyAvgSessionInput:
    work_id: int
    cycle_number: int
    session_rome_date: date
    reading_format: str
    pages_read: int


@dataclass(frozen=True, slots=True)
class DailyAvgCycleInput:
    """Ciclo chiuso (lettura finita o abbandono) o aperto (in lettura/pausa) per il calcolo della media."""

    work_id: int
    cycle_number: int
    kind: str  # 'log' | 'abandoned' | 'open'
    started_rome_date: Optional[date]
    end_rome_date: Optional[date]
    end_precision: str  # 'day' | 'year' | 'unknown' | 'open'
    residual_pages: int


def compute_reading_streaks(
    session_rome_dates: Iterable[date],
    *,
    today_rome: date,
) -> Tuple[int, int]:
    """
    Calcola `(current_streak_days, best_streak_days)` da sole sessioni reali (audiolibri compresi).
    Se oggi non ci sono ancora sessioni ma ieri sì, la serie attuale resta valida fino a fine giornata `Europe/Rome`.
    """
    unique_days: Set[date] = set(session_rome_dates)
    if not unique_days:
        return 0, 0

    sorted_days = sorted(unique_days)
    best = 1
    run = 1
    for idx in range(1, len(sorted_days)):
        if (sorted_days[idx] - sorted_days[idx - 1]).days == 1:
            run += 1
            if run > best:
                best = run
        else:
            run = 1

    current = 0
    cursor = today_rome if today_rome in unique_days else (today_rome - timedelta(days=1))
    while cursor in unique_days:
        current += 1
        cursor -= timedelta(days=1)

    return current, best


def _clip_interval(
    start_d: date,
    end_d: date,
    filter_start: Optional[date],
    filter_end: Optional[date],
) -> Optional[Tuple[date, date]]:
    if end_d < start_d:
        return None
    s = max(start_d, filter_start) if filter_start is not None else start_d
    e = min(end_d, filter_end) if filter_end is not None else end_d
    if e < s:
        return None
    return s, e


def _count_distinct_days_from_intervals(intervals: Sequence[Tuple[date, date]]) -> int:
    if not intervals:
        return 0
    ordered = sorted(intervals, key=lambda iv: (iv[0], iv[1]))
    merged_start, merged_end = ordered[0]
    total_days = 0
    for s, e in ordered[1:]:
        if s <= merged_end + timedelta(days=1):
            if e > merged_end:
                merged_end = e
        else:
            total_days += (merged_end - merged_start).days + 1
            merged_start, merged_end = s, e
    total_days += (merged_end - merged_start).days + 1
    return total_days


def compute_daily_pages_average(
    *,
    sessions: Sequence[DailyAvgSessionInput],
    cycles: Sequence[DailyAvgCycleInput],
    filter_start: Optional[date] = None,
    filter_end: Optional[date] = None,
) -> BookDailyPagesAverageResponse:
    """Calcola la media giornaliera pagine su giorni DISTINTI coperti secondo le regole del piano."""
    if filter_start is not None and filter_end is not None and filter_end < filter_start:
        filter_start, filter_end = filter_end, filter_start

    # Raggruppa le sessioni con pagine reali (audiolibri sempre esclusi) per (work_id, cycle_number)
    sessions_by_cycle: Dict[Tuple[int, int], List[DailyAvgSessionInput]] = defaultdict(list)
    for s in sessions:
        if s.pages_read <= 0:
            continue
        is_ab = getattr(s, "is_audiobook", None)
        if is_ab is True or (is_ab is None and (s.reading_format or "").strip().lower() == "audiobook"):
            continue
        sessions_by_cycle[(s.work_id, s.cycle_number)].append(s)

    cycles_by_key: Dict[Tuple[int, int], DailyAvgCycleInput] = {}
    for c in cycles:
        key = (c.work_id, c.cycle_number)
        # Priorità: ciclo chiuso ('log' / 'abandoned') prevale su 'open' sullo stesso (work, cycle)
        prev = cycles_by_key.get(key)
        if prev is None or (prev.kind == "open" and c.kind != "open"):
            cycles_by_key[key] = c

    # Eventuali sessioni appartenenti a cicli non presenti in cycles (es. letture ancora in corso)
    for key in sessions_by_cycle:
        if key not in cycles_by_key:
            cycles_by_key[key] = DailyAvgCycleInput(
                work_id=key[0],
                cycle_number=key[1],
                kind="open",
                started_rome_date=None,
                end_rome_date=None,
                end_precision="open",
                residual_pages=0,
            )

    included_pages_exact = 0.0
    excluded_residual_no_start = 0
    covered_intervals: List[Tuple[date, date]] = []

    for key, cyc in cycles_by_key.items():
        cyc_sessions = sessions_by_cycle.get(key, [])
        # Sessioni dentro il filtro date
        in_filter_sessions = [
            s
            for s in cyc_sessions
            if (filter_start is None or s.session_rome_date >= filter_start)
            and (filter_end is None or s.session_rome_date <= filter_end)
        ]
        sess_pages_in_filter = sum(s.pages_read for s in in_filter_sessions)

        # Valutazione residuo del ciclo
        res_pages = max(0, int(cyc.residual_pages or 0))
        res_included_in_filter = 0.0
        has_valid_residual_span = (
            cyc.kind in ("log", "abandoned")
            and cyc.end_precision == "day"
            and cyc.started_rome_date is not None
            and cyc.end_rome_date is not None
            and cyc.started_rome_date <= cyc.end_rome_date
        )

        if res_pages > 0:
            if has_valid_residual_span and cyc.started_rome_date and cyc.end_rome_date:
                total_span_days = (cyc.end_rome_date - cyc.started_rome_date).days + 1
                clipped_res = _clip_interval(
                    cyc.started_rome_date, cyc.end_rome_date, filter_start, filter_end
                )
                if clipped_res is not None:
                    clipped_days = (clipped_res[1] - clipped_res[0]).days + 1
                    res_included_in_filter = res_pages * (clipped_days / total_span_days)
            else:
                # Residuo senza data di inizio o senza data fine precisa -> escluso dalla media
                if cyc.end_precision == "day" and cyc.end_rome_date is not None:
                    if (filter_start is None or cyc.end_rome_date >= filter_start) and (
                        filter_end is None or cyc.end_rome_date <= filter_end
                    ):
                        excluded_residual_no_start += res_pages
                elif filter_start is None and filter_end is None:
                    excluded_residual_no_start += res_pages

        cycle_pages_in_filter = float(sess_pages_in_filter) + res_included_in_filter
        if cycle_pages_in_filter <= 0.0:
            continue

        # Determina il periodo [p_start, p_end] di questa lettura inclusa
        all_sess_dates = [s.session_rome_date for s in cyc_sessions]
        first_sess = min(all_sess_dates) if all_sess_dates else None
        last_sess = max(all_sess_dates) if all_sess_dates else None

        if cyc.kind in ("log", "abandoned") and cyc.end_precision == "day" and cyc.end_rome_date is not None:
            if cyc.started_rome_date is not None:
                p_start = min(cyc.started_rome_date, first_sess) if first_sess is not None else cyc.started_rome_date
                p_end = max(cyc.end_rome_date, last_sess) if last_sess is not None else cyc.end_rome_date
            else:
                # Senza data di inizio il residuo non entra -> contano solo le sessioni reali
                if first_sess is None or last_sess is None:
                    continue
                p_start = first_sess
                p_end = last_sess
        else:
            # Lettura in corso o chiusa con 'year'/'unknown': solo sessioni reali (o inizio esplicito se in corso)
            if first_sess is None or last_sess is None:
                continue
            if cyc.kind == "open" and cyc.started_rome_date is not None and cyc.started_rome_date <= last_sess:
                p_start = min(cyc.started_rome_date, first_sess)
            else:
                p_start = first_sess
            p_end = last_sess

        clipped_cycle = _clip_interval(p_start, p_end, filter_start, filter_end)
        if clipped_cycle is None:
            continue

        included_pages_exact += cycle_pages_in_filter
        covered_intervals.append(clipped_cycle)

    distinct_days = _count_distinct_days_from_intervals(covered_intervals)
    if distinct_days <= 0 or included_pages_exact <= 0.0:
        return BookDailyPagesAverageResponse(
            avg_pages_per_day=None,
            included_pages=0.0,
            distinct_active_days=0,
            excluded_residual_pages_no_start_date=excluded_residual_no_start,
            has_sufficient_data=False,
        )

    return BookDailyPagesAverageResponse(
        avg_pages_per_day=round(included_pages_exact / distinct_days, 1),
        included_pages=round(included_pages_exact, 2),
        distinct_active_days=distinct_days,
        excluded_residual_pages_no_start_date=excluded_residual_no_start,
        has_sufficient_data=True,
    )


def compute_daily_pages_distribution_map(
    *,
    sessions: Sequence[DailyAvgSessionInput],
    cycles: Sequence[DailyAvgCycleInput],
    precomputed_session_daily: Optional[Dict[date, float]] = None,
) -> Tuple[Dict[date, float], Optional[date]]:
    """
    Costruisce la mappa `{data_rome: pagine_esatte}` usando la distribuzione approvata:
    - sessioni reali (`pages_read > 0`, audiolibri esclusi) nel loro giorno esatto;
    - residui distribuiti uniformemente su `[started_rome_date, end_rome_date]` SOLO se esiste
      `started_rome_date` esplicita e `end_precision == 'day'` (mai letture senza data di inizio).
    """
    if precomputed_session_daily is not None:
        daily: Dict[date, float] = defaultdict(float, precomputed_session_daily)
    else:
        daily = defaultdict(float)
        for s in sessions:
            if s.pages_read <= 0:
                continue
            is_ab = getattr(s, "is_audiobook", None)
            if is_ab is True or (is_ab is None and (s.reading_format or "").strip().lower() == "audiobook"):
                continue
            daily[s.session_rome_date] += float(s.pages_read)

    seen_cycles: Set[Tuple[int, int]] = set()
    for c in cycles:
        key = (c.work_id, c.cycle_number)
        if key in seen_cycles or c.kind not in ("log", "abandoned"):
            continue
        seen_cycles.add(key)
        res_pages = max(0, int(c.residual_pages or 0))
        if (
            res_pages > 0
            and c.end_precision == "day"
            and c.started_rome_date is not None
            and c.end_rome_date is not None
            and c.started_rome_date <= c.end_rome_date
        ):
            span_days = (c.end_rome_date - c.started_rome_date).days + 1
            share = float(res_pages) / float(span_days)
            cur = c.started_rome_date
            for _ in range(span_days):
                daily[cur] += share
                cur += timedelta(days=1)

    useful_dates = [d for d, p in daily.items() if p > 0.0]
    first_useful = min(useful_dates) if useful_dates else None
    return dict(daily), first_useful


def compute_reading_speed_30d(
    daily_pages: Dict[date, float],
    first_useful_date: Optional[date],
    *,
    today_rome: date,
) -> Tuple[Optional[float], float, int, bool]:
    """
    Velocità di lettura ultimi 30 giorni:
    - somma le pagine distribuite nei giorni `[today - 29, today]`;
    - divide per 30 (contando anche i giorni senza lettura), oppure per i giorni trascorsi dalla
      prima lettura utile se più recente, con minimo 7;
    - restituisce `(pages_per_day | None, pages_in_window, window_days, is_clamped)`.
    """
    window_start = today_rome - timedelta(days=29)
    pages_30d = sum(p for d, p in daily_pages.items() if window_start <= d <= today_rome)
    if pages_30d <= 0.0 or first_useful_date is None:
        return None, 0.0, 30, False

    if first_useful_date > window_start:
        elapsed = max(1, (today_rome - first_useful_date).days + 1)
        denom = max(7, min(30, elapsed))
        clamped = denom < 30
    else:
        denom = 30
        clamped = False

    return round(pages_30d / float(denom), 1), round(pages_30d, 2), denom, clamped


def compute_reading_speed_for_period(
    daily_pages: Dict[date, float],
    *,
    filter_start: Optional[date],
    filter_end: Optional[date],
    today_rome: date,
) -> Tuple[Optional[float], float, int]:
    """
    Velocità di lettura media nel periodo scelto `[filter_start, filter_end]`:
    - somma solo le pagine reali/distribuite nei giorni del periodo fino a `today_rome` (mai giorni futuri);
    - divide per i giorni del periodo già trascorsi (compresi quelli senza lettura);
    - se il periodo è interamente futuro o senza pagine utili, ritorna `(None, 0.0, 0)`.
    """
    s_d, e_d = filter_start, filter_end
    if s_d is not None and e_d is not None and e_d < s_d:
        s_d, e_d = e_d, s_d

    if s_d is not None and s_d > today_rome:
        return None, 0.0, 0

    eff_end = min(e_d, today_rome) if e_d is not None else today_rome
    period_dates = [
        d for d, p in daily_pages.items()
        if p > 0.0 and (s_d is None or d >= s_d) and d <= eff_end
    ]
    if not period_dates:
        elapsed = max(0, (eff_end - s_d).days + 1) if s_d is not None and eff_end >= s_d else 0
        return None, 0.0, elapsed

    eff_start = s_d if s_d is not None else min(period_dates)
    if eff_end < eff_start:
        return None, 0.0, 0

    elapsed_days = (eff_end - eff_start).days + 1
    period_pages = sum(daily_pages[d] for d in period_dates)
    if period_pages <= 0.0 or elapsed_days <= 0:
        return None, 0.0, max(0, elapsed_days)

    raw_pace = period_pages / float(elapsed_days)
    pace = round(raw_pace, 1)
    if pace <= 0.0:
        pace = 0.1
    return pace, round(period_pages, 2), elapsed_days
