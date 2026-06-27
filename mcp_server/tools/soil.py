"""
AgroSentinel - Soil / Climate Tool (MCP Tool Interface)

Fetches agricultural soil and near-surface climate parameters from the
NASA POWER (Prediction Of Worldwide Energy Resources) API.

NASA POWER provides satellite-derived, modeled data at ~0.5° resolution.
API docs: https://power.larc.nasa.gov/docs/services/api/

Parameters requested (AG community):
    T2M         – Temperature at 2 meters (°C)
    T2M_MAX     – Max temperature at 2 meters (°C)
    T2M_MIN     – Min temperature at 2 meters (°C)
    RH2M        – Relative humidity at 2 meters (%)
    GWETROOT    – Root-zone soil wetness (0-1 fraction)
    GWETPROF    – Profile soil moisture (0-1 fraction)
    PRECTOTCORR – Precipitation corrected (mm/day)

Returns data for the most recent 7 calendar days to give the Conditions
Agent enough temporal context to assess disease risk trends.
"""

import logging
from datetime import date, timedelta

import httpx

logger = logging.getLogger(__name__)

NASA_POWER_API_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"

_TIMEOUT = httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0)

# Global client managed by FastAPI lifespan context. Falls back to lazy load if None.
http_client: httpx.AsyncClient = None

def get_client() -> httpx.AsyncClient:
    global http_client
    if http_client is None:
        http_client = httpx.AsyncClient(timeout=_TIMEOUT)
    return http_client

# Parameters relevant to agricultural disease risk assessment
_PARAMETERS = [
    "T2M",           # Mean temp at 2m
    "T2M_MAX",       # Max temp at 2m
    "T2M_MIN",       # Min temp at 2m
    "RH2M",          # Relative humidity at 2m
    "GWETROOT",      # Root-zone soil wetness (fraction)
    "GWETPROF",      # Profile soil moisture (fraction)
    "PRECTOTCORR",   # Corrected precipitation (mm/day)
]


async def fetch_soil_report(latitude: float, longitude: float) -> dict:
    """
    Queries NASA POWER for soil and near-surface climate parameters
    over the most recent 7 days.

    Args:
        latitude: GPS latitude  (-90 to 90).
        longitude: GPS longitude (-180 to 180).

    Returns:
        dict with keys:
            location   – echoed lat/lon
            period     – { start: "YYYYMMDD", end: "YYYYMMDD" }
            daily_data – list of dicts, one per day, each containing:
                         date, t2m_c, t2m_max_c, t2m_min_c,
                         rh2m_pct, gwetroot, gwetprof, precip_mm
            averages   – averaged values across the period for quick reference

    Raises:
        httpx.HTTPStatusError: non-2xx from NASA POWER.
        httpx.RequestError:    network / DNS failure.
    """
    # NASA POWER data has ~2-day latency; request up to yesterday
    end_date = date.today() - timedelta(days=1)
    start_date = end_date - timedelta(days=6)  # 7-day window

    params = {
        "parameters": ",".join(_PARAMETERS),
        "community": "ag",
        "latitude": latitude,
        "longitude": longitude,
        "start": start_date.strftime("%Y%m%d"),
        "end": end_date.strftime("%Y%m%d"),
        "format": "json",
    }

    logger.info(
        "NASA POWER request for (%.4f, %.4f) from %s to %s",
        latitude, longitude, params["start"], params["end"],
    )

    client = get_client()
    response = await client.get(NASA_POWER_API_URL, params=params)
    response.raise_for_status()
    raw = response.json()

    # --------------- reshape into a clean contract ---------------
    raw_params = raw.get("properties", {}).get("parameter", {})

    # NASA POWER returns { "PARAM_NAME": { "YYYYMMDD": value, ... }, ... }
    # Collect all date keys from any parameter
    all_dates = sorted(
        set().union(*(d.keys() for d in raw_params.values() if isinstance(d, dict)))
    )

    daily_data = []
    for day_key in all_dates:
        daily_data.append({
            "date": f"{day_key[:4]}-{day_key[4:6]}-{day_key[6:8]}",
            "t2m_c": _safe_val(raw_params, "T2M", day_key),
            "t2m_max_c": _safe_val(raw_params, "T2M_MAX", day_key),
            "t2m_min_c": _safe_val(raw_params, "T2M_MIN", day_key),
            "rh2m_pct": _safe_val(raw_params, "RH2M", day_key),
            "gwetroot": _safe_val(raw_params, "GWETROOT", day_key),
            "gwetprof": _safe_val(raw_params, "GWETPROF", day_key),
            "precip_mm": _safe_val(raw_params, "PRECTOTCORR", day_key),
        })

    # Compute simple averages for quick-reference summary
    averages = {}
    for field in ["t2m_c", "t2m_max_c", "t2m_min_c", "rh2m_pct",
                   "gwetroot", "gwetprof", "precip_mm"]:
        values = [d[field] for d in daily_data if d[field] is not None]
        averages[field] = round(sum(values) / len(values), 3) if values else None

    result = {
        "location": {"latitude": latitude, "longitude": longitude},
        "period": {
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
        },
        "daily_data": daily_data,
        "averages": averages,
    }

    logger.info(
        "NASA POWER OK — %d days returned, avg root moisture %.3f",
        len(daily_data),
        averages.get("gwetroot", 0) or 0,
    )
    return result


def _safe_val(raw_params: dict, param_name: str, day_key: str):
    """
    Extracts a single value from the NASA POWER response, returning None
    when the parameter or date is missing or when NASA fills with -999.0
    (their sentinel for missing data).
    """
    param_dict = raw_params.get(param_name, {})
    val = param_dict.get(day_key)
    if val is None or val == -999.0:
        return None
    return val
