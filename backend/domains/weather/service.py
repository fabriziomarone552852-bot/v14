"""
Weather domain forecast service ("Caldo" / Active Forecast).
Integrates Open-Meteo Forecast API with 2-tier persistent caching (RAM + PostgreSQL
`external_service_cache`, 30 min fresh TTL, max 24h stale fallback, Europe/Rome
past-hour/past-day filtering).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional
import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.external_cache import (
    EXTERNAL_HTTP_TIMEOUT,
    clear_external_ram_cache,
    get_or_fetch_cached,
    now_rome,
    now_utc,
)
from backend.domains.weather.geocoding import HEADERS, reverse_geocode, search_locations
from backend.domains.weather.history import get_weather_history
from backend.domains.weather.parser import (
    CURRENT_FIELDS,
    DAILY_FIELDS_FORECAST,
    HOURLY_FIELDS_FORECAST,
    get_coord_key,
    parse_daily,
    parse_hourly_and_current_extras,
    to_float,
    to_int,
)
from backend.domains.weather.schemas import CurrentWeather, WeatherForecastResponse
from backend.domains.weather.wmo_codes import wmo_code_to_symbol

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_FORECAST_CACHE_NS = "weather_forecast"
WEATHER_CACHE_TTL_SECONDS = 1800  # 30 minuti
WEATHER_MAX_STALE_AGE_SECONDS = 86400  # 24 ore max (Precisazione 8)
WEATHER_UNAVAILABLE_DETAIL = "Previsioni non disponibili"

__all__ = [
    "get_weather_forecast",
    "get_weather_history",
    "search_locations",
    "reverse_geocode",
    "clear_weather_ram_cache",
]


def clear_weather_ram_cache() -> None:
    """Svuota le cache meteo in RAM (usato nei test per simulare un riavvio del server)."""
    clear_external_ram_cache(WEATHER_FORECAST_CACHE_NS)
    clear_external_ram_cache("weather_history")


def _prune_past_weather_rome(
    response: WeatherForecastResponse,
    reference_utc: datetime,
) -> WeatherForecastResponse:
    """
    Rimuove ore e giorni già passati in `Europe/Rome` quando si servono dati meteo da cache
    (Precisazione 8), aggiornando `current` all'ora attuale/prossima disponibile se stale.
    """
    now_it = now_rome(reference_utc)
    today_iso = now_it.date().isoformat()
    current_hour_prefix = now_it.strftime("%Y-%m-%dT%H")

    future_hourly = [h for h in response.hourly if h.time[:13] >= current_hour_prefix]
    future_daily = [d for d in response.daily if d.date >= today_iso]

    if not future_daily:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=WEATHER_UNAVAILABLE_DETAIL,
        )

    updated_current = response.current
    if future_hourly and (
        response.stale or response.current.time[:13] < current_hour_prefix
    ):
        slot = next(
            (h for h in future_hourly if h.time[:13] == current_hour_prefix),
            future_hourly[0],
        )
        updated_current = response.current.model_copy(
            update={
                "time": slot.time,
                "temperature": slot.temperature,
                "apparent_temperature": (
                    slot.apparent_temperature
                    if slot.apparent_temperature is not None
                    else response.current.apparent_temperature
                ),
                "weather_code": slot.weather_code,
                "is_day": slot.is_day,
                "symbol_code": slot.symbol_code,
                "precipitation_amount": slot.precipitation_amount,
                "precipitation_probability": (
                    slot.precipitation_probability
                    if slot.precipitation_probability is not None
                    else response.current.precipitation_probability
                ),
                "humidity": (
                    slot.humidity
                    if slot.humidity is not None
                    else response.current.humidity
                ),
                "wind_speed": (
                    slot.wind_speed
                    if slot.wind_speed is not None
                    else response.current.wind_speed
                ),
                "cloud_area_fraction": (
                    slot.cloud_area_fraction
                    if slot.cloud_area_fraction is not None
                    else response.current.cloud_area_fraction
                ),
                "pressure_msl": (
                    slot.pressure_msl
                    if slot.pressure_msl is not None
                    else response.current.pressure_msl
                ),
                "uv_index": (
                    slot.uv_index
                    if slot.uv_index is not None
                    else response.current.uv_index
                ),
            }
        )

    return response.model_copy(
        update={
            "current": updated_current,
            "daily": future_daily,
            "hourly": future_hourly,
        }
    )


async def _fetch_open_meteo_forecast_payload(
    *,
    lat: float,
    lon: float,
    city_name: Optional[str],
    safe_days: int,
    safe_past: int,
    fetched_at_utc: datetime,
) -> Dict[str, Any]:
    params: Dict[str, str] = {
        "latitude": f"{lat:.4f}",
        "longitude": f"{lon:.4f}",
        "current": CURRENT_FIELDS,
        "hourly": HOURLY_FIELDS_FORECAST,
        "daily": DAILY_FIELDS_FORECAST,
        "timezone": "auto",
        "wind_speed_unit": "kmh",
        "forecast_days": str(safe_days),
    }
    if safe_past > 0:
        params["past_days"] = str(safe_past)

    async with httpx.AsyncClient(
        timeout=EXTERNAL_HTTP_TIMEOUT,
        headers=HEADERS,
    ) as client:
        resp = await client.get(OPEN_METEO_FORECAST_URL, params=params)
        if resp.status_code == 429:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Troppe richieste alle API meteo Open-Meteo.",
            )
        if resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Errore dal servizio meteo Open-Meteo: {resp.status_code}",
            )
        data: Dict[str, Any] = resp.json()

    current_raw: Dict[str, Any] = data.get("current") or {}
    hourly_raw: Dict[str, Any] = data.get("hourly") or {}
    daily_raw: Dict[str, Any] = data.get("daily") or {}

    if not current_raw:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Nessun dato meteorologico disponibile da Open-Meteo.",
        )

    current_time = str(current_raw.get("time") or "")
    current_code = to_int(current_raw.get("weather_code"), default=3) or 3
    current_is_day = bool(current_raw.get("is_day", 1))

    hourly_list, current_precip_prob, current_uv = parse_hourly_and_current_extras(
        hourly_raw=hourly_raw,
        current_time=current_time,
    )
    daily_list = parse_daily(daily_raw=daily_raw, hourly_raw=hourly_raw)

    current_weather = CurrentWeather(
        time=current_time,
        temperature=to_float(current_raw.get("temperature_2m"), default=0.0, digits=1) or 0.0,
        apparent_temperature=to_float(current_raw.get("apparent_temperature"), digits=1),
        weather_code=current_code,
        is_day=current_is_day,
        symbol_code=wmo_code_to_symbol(current_code, current_is_day),
        precipitation_amount=to_float(current_raw.get("precipitation"), default=0.0, digits=1) or 0.0,
        precipitation_probability=current_precip_prob,
        humidity=to_float(current_raw.get("relative_humidity_2m"), default=0.0, digits=0) or 0.0,
        wind_speed=to_float(current_raw.get("wind_speed_10m"), default=0.0, digits=1) or 0.0,
        wind_gusts=to_float(current_raw.get("wind_gusts_10m"), digits=1),
        wind_direction=to_float(current_raw.get("wind_direction_10m"), digits=0),
        cloud_area_fraction=to_float(current_raw.get("cloud_cover"), digits=0),
        pressure_msl=to_float(current_raw.get("pressure_msl"), digits=1),
        uv_index=current_uv,
    )

    forecast_response = WeatherForecastResponse(
        provider="open-meteo",
        latitude=lat,
        longitude=lon,
        city_name=city_name,
        timezone=data.get("timezone"),
        timezone_abbreviation=data.get("timezone_abbreviation"),
        elevation=to_float(data.get("elevation"), digits=0),
        updated_at=fetched_at_utc.isoformat(),
        from_cache=False,
        stale=False,
        cached_at=fetched_at_utc.isoformat(),
        current=current_weather,
        daily=daily_list,
        hourly=hourly_list,
    )
    return forecast_response.model_dump(mode="json")


async def get_weather_forecast(
    lat: float,
    lon: float,
    city_name: Optional[str] = None,
    forecast_days: int = 16,
    past_days: int = 7,
    *,
    db: Optional[Session] = None,
    now_override_utc: Optional[datetime] = None,
) -> WeatherForecastResponse:
    """
    Recupera le previsioni meteo da Open-Meteo con cache persistente RAM + DB (30 min TTL)
    e fallback sull'ultima copia valida entro 24 ore (filtrando ore e giorni passati
    in `Europe/Rome`). Oltre 24 ore senza risposta solleva `503 Previsioni non disponibili`.
    """
    safe_days = max(1, min(forecast_days, 16))
    safe_past = max(0, min(past_days, 14))
    cache_key = f"{get_coord_key(lat, lon)}:{safe_days}:p{safe_past}"
    eff_now = now_override_utc or now_utc()

    cached = await get_or_fetch_cached(
        namespace=WEATHER_FORECAST_CACHE_NS,
        raw_key=cache_key,
        ttl_seconds=WEATHER_CACHE_TTL_SECONDS,
        max_stale_age_seconds=WEATHER_MAX_STALE_AGE_SECONDS,
        fetcher=lambda: _fetch_open_meteo_forecast_payload(
            lat=lat,
            lon=lon,
            city_name=city_name,
            safe_days=safe_days,
            safe_past=safe_past,
            fetched_at_utc=eff_now,
        ),
        db=db,
        now_override_utc=eff_now,
        unavailable_detail=WEATHER_UNAVAILABLE_DETAIL,
    )

    cached_at_iso = cached.cached_at.isoformat()
    response = WeatherForecastResponse.model_validate(cached.payload).model_copy(
        update={
            "city_name": city_name or cached.payload.get("city_name"),
            "updated_at": cached_at_iso,
            "from_cache": cached.from_cache,
            "stale": cached.stale,
            "cached_at": cached_at_iso,
        }
    )

    if cached.from_cache:
        response = _prune_past_weather_rome(response, eff_now)

    return response
