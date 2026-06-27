"""
AgroSentinel - Weather Tool (MCP Tool Interface)

Fetches a 7-day rainfall forecast plus current atmospheric conditions from the
Open-Meteo Forecast API for a given latitude/longitude.

Open-Meteo is a free, open-source weather API that requires no API key.
API docs: https://open-meteo.com/en/docs

Returns a structured dict with:
- current conditions (temperature, humidity, precipitation, wind speed)
- 7-day daily forecast (dates, max/min temps, total precipitation, dominant wind)
"""

import logging
from datetime import date

import httpx

logger = logging.getLogger(__name__)

OPEN_METEO_API_URL = "https://api.open-meteo.com/v1/forecast"

# Shared timeout: 10 seconds connect, 15 seconds read
_TIMEOUT = httpx.Timeout(connect=10.0, read=15.0, write=10.0, pool=10.0)

# Global client managed by FastAPI lifespan context. Falls back to lazy load if None.
http_client: httpx.AsyncClient = None

def get_client() -> httpx.AsyncClient:
    global http_client
    if http_client is None:
        http_client = httpx.AsyncClient(timeout=_TIMEOUT)
    return http_client


async def fetch_weather_report(latitude: float, longitude: float) -> dict:
    """
    Queries Open-Meteo for current weather and a 7-day rainfall forecast.

    Args:
        latitude: GPS latitude  (-90 to 90).
        longitude: GPS longitude (-180 to 180).

    Returns:
        dict with keys:
            location      – echoed lat/lon
            current       – snapshot: temperature_c, humidity_pct,
                            precipitation_mm, wind_speed_kmh
            forecast_days – list of 7 dicts, each containing:
                            date, temp_max_c, temp_min_c,
                            precipitation_sum_mm, dominant_wind_dir

    Raises:
        httpx.HTTPStatusError: non-2xx response from Open-Meteo.
        httpx.RequestError:    network / DNS failure.
    """
    params = {
        "latitude": latitude,
        "longitude": longitude,
        # Current snapshot
        "current": ",".join([
            "temperature_2m",
            "relative_humidity_2m",
            "precipitation",
            "wind_speed_10m",
        ]),
        # 7-day daily forecast
        "daily": ",".join([
            "temperature_2m_max",
            "temperature_2m_min",
            "precipitation_sum",
            "wind_direction_10m_dominant",
        ]),
        "timezone": "auto",
        "forecast_days": 7,
    }

    logger.info("Open-Meteo request for (%.4f, %.4f)", latitude, longitude)

    client = get_client()
    response = await client.get(OPEN_METEO_API_URL, params=params)
    response.raise_for_status()
    raw = response.json()

    # --------------- reshape into a clean contract ---------------
    current_block = raw.get("current", {})
    daily_block = raw.get("daily", {})

    current = {
        "temperature_c": current_block.get("temperature_2m"),
        "humidity_pct": current_block.get("relative_humidity_2m"),
        "precipitation_mm": current_block.get("precipitation"),
        "wind_speed_kmh": current_block.get("wind_speed_10m"),
    }

    # Build a list of per-day forecast dicts
    dates = daily_block.get("time", [])
    temp_maxes = daily_block.get("temperature_2m_max", [])
    temp_mins = daily_block.get("temperature_2m_min", [])
    precip_sums = daily_block.get("precipitation_sum", [])
    wind_dirs = daily_block.get("wind_direction_10m_dominant", [])

    forecast_days = []
    for i, day_date in enumerate(dates):
        forecast_days.append({
            "date": day_date,
            "temp_max_c": temp_maxes[i] if i < len(temp_maxes) else None,
            "temp_min_c": temp_mins[i] if i < len(temp_mins) else None,
            "precipitation_sum_mm": precip_sums[i] if i < len(precip_sums) else None,
            "dominant_wind_dir_deg": wind_dirs[i] if i < len(wind_dirs) else None,
        })

    result = {
        "location": {"latitude": latitude, "longitude": longitude},
        "current": current,
        "forecast_days": forecast_days,
    }

    logger.info(
        "Open-Meteo OK — current %.1f°C / %s%% RH, %d forecast days",
        current.get("temperature_c", 0),
        current.get("humidity_pct", "?"),
        len(forecast_days),
    )
    return result
