"""
AgroSentinel - MCP Tool Connectivity Test

Standalone script that calls each MCP tool function directly (bypassing the
MCP server framing) to verify that the underlying Open-Meteo and NASA POWER
API integrations work with real network requests.

Usage:
    python -m tests.test_mcp_tools              (from project root)
    python tests/test_mcp_tools.py              (direct execution)

Defaults to Lahore, Pakistan (31.5497, 74.3436) as the test coordinate.
Override with environment variables TEST_LAT and TEST_LON.
"""

import asyncio
import json
import os
import sys
import time

# Force UTF-8 stdout on Windows to prevent cp1252 encoding crashes.
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Ensure project root is on the import path when running directly
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcp_server.tools.weather import fetch_weather_report
from mcp_server.tools.soil import fetch_soil_report

# ── Test coordinates (default: Lahore, PK) ────────────────────────────
TEST_LAT = float(os.getenv("TEST_LAT", "31.5497"))
TEST_LON = float(os.getenv("TEST_LON", "74.3436"))

SEPARATOR = "=" * 70


async def test_weather() -> bool:
    """Calls the real Open-Meteo API and validates the structured result."""
    print(f"\n{SEPARATOR}")
    print(f"  TEST: get_weather  ({TEST_LAT}, {TEST_LON})")
    print(SEPARATOR)

    start = time.perf_counter()
    try:
        result = await fetch_weather_report(TEST_LAT, TEST_LON)
        elapsed = time.perf_counter() - start

        print(f"\n[PASS]  Open-Meteo responded in {elapsed:.2f}s\n")
        print(json.dumps(result, indent=2))

        # ── Structural assertions ──────────────────────────────────
        assert "current" in result, "Missing 'current' key"
        assert "forecast_days" in result, "Missing 'forecast_days' key"
        assert isinstance(result["forecast_days"], list), "'forecast_days' is not a list"
        assert len(result["forecast_days"]) > 0, "forecast_days is empty"

        # Verify each forecast day has the expected fields
        expected_day_keys = {"date", "temp_max_c", "temp_min_c",
                             "precipitation_sum_mm", "dominant_wind_dir_deg"}
        for i, day in enumerate(result["forecast_days"]):
            missing = expected_day_keys - set(day.keys())
            assert not missing, f"forecast_days[{i}] missing keys: {missing}"

        # Verify current snapshot has expected fields
        expected_current_keys = {"temperature_c", "humidity_pct",
                                 "precipitation_mm", "wind_speed_kmh"}
        missing_current = expected_current_keys - set(result["current"].keys())
        assert not missing_current, f"'current' missing keys: {missing_current}"

        print(f"\n[PASS]  All assertions passed  ({len(result['forecast_days'])} forecast days)")
        return True

    except AssertionError as ae:
        elapsed = time.perf_counter() - start
        print(f"\n[FAIL]  Weather assertion failed after {elapsed:.2f}s")
        print(f"    Assertion: {ae}")
        return False
    except Exception as exc:
        elapsed = time.perf_counter() - start
        print(f"\n[FAIL]  Weather test FAILED after {elapsed:.2f}s")
        print(f"    Error: {type(exc).__name__}: {exc}")
        return False


async def test_soil() -> bool:
    """Calls the real NASA POWER API and validates the structured result."""
    print(f"\n{SEPARATOR}")
    print(f"  TEST: get_soil  ({TEST_LAT}, {TEST_LON})")
    print(SEPARATOR)

    start = time.perf_counter()
    try:
        result = await fetch_soil_report(TEST_LAT, TEST_LON)
        elapsed = time.perf_counter() - start

        print(f"\n[PASS]  NASA POWER responded in {elapsed:.2f}s\n")
        print(json.dumps(result, indent=2))

        # ── Structural assertions ──────────────────────────────────
        assert "daily_data" in result, "Missing 'daily_data' key"
        assert "averages" in result, "Missing 'averages' key"
        assert "period" in result, "Missing 'period' key"
        assert isinstance(result["daily_data"], list), "'daily_data' is not a list"
        assert len(result["daily_data"]) > 0, "daily_data is empty"

        # Verify each daily record has the expected fields
        expected_day_keys = {"date", "t2m_c", "t2m_max_c", "t2m_min_c",
                             "rh2m_pct", "gwetroot", "gwetprof", "precip_mm"}
        for i, day in enumerate(result["daily_data"]):
            missing = expected_day_keys - set(day.keys())
            assert not missing, f"daily_data[{i}] missing keys: {missing}"

        # Verify averages contains the same metric keys
        expected_avg_keys = {"t2m_c", "t2m_max_c", "t2m_min_c",
                             "rh2m_pct", "gwetroot", "gwetprof", "precip_mm"}
        missing_avg = expected_avg_keys - set(result["averages"].keys())
        assert not missing_avg, f"'averages' missing keys: {missing_avg}"

        print(f"\n[PASS]  All assertions passed  ({len(result['daily_data'])} days of data)")
        return True

    except AssertionError as ae:
        elapsed = time.perf_counter() - start
        print(f"\n[FAIL]  Soil assertion failed after {elapsed:.2f}s")
        print(f"    Assertion: {ae}")
        return False
    except Exception as exc:
        elapsed = time.perf_counter() - start
        print(f"\n[FAIL]  Soil test FAILED after {elapsed:.2f}s")
        print(f"    Error: {type(exc).__name__}: {exc}")
        return False


async def main():
    print("\nAgroSentinel - MCP Tool Connectivity Test")
    print(f"Test coordinates: ({TEST_LAT}, {TEST_LON})\n")

    weather_ok = await test_weather()
    soil_ok = await test_soil()

    print(f"\n{SEPARATOR}")
    print("  SUMMARY")
    print(SEPARATOR)
    print(f"  Weather (Open-Meteo):    {'PASS' if weather_ok else 'FAIL'}")
    print(f"  Soil    (NASA POWER):    {'PASS' if soil_ok else 'FAIL'}")
    print(SEPARATOR)

    if not (weather_ok and soil_ok):
        sys.exit(1)

    print("\nAll connectivity tests passed.")


if __name__ == "__main__":
    asyncio.run(main())
