"""
AgroSentinel - Conditions Agent Test Suite

Tests the disease-specific trigger logic in ConditionsAgent by injecting
mocked MCP tool responses.  The MCP session is *not* started for real;
instead we patch the module-level ``_mcp_session`` with a mock that returns
pre-built weather and soil payloads.

Usage:
    python -m tests.test_conditions_agent          (from project root)
    python tests/test_conditions_agent.py          (direct execution)

Scenarios covered:
    1. early_blight / high rainfall / high confidence  → trigger_met = True
    2. late_blight  / low rainfall  / high confidence   → trigger_met = False
    3. tylcv        / high confidence                   → trigger_met = True
    4. tylcv        / low confidence                    → trigger_met = False
"""

import asyncio
import json
import os
import sys
import types
from unittest.mock import AsyncMock, MagicMock

# Force UTF-8 stdout on Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Ensure project root is on the import path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agents.conditions_agent as conditions_module
from agents.conditions_agent import ConditionsAgent

SEPARATOR = "=" * 70

# ── Mocked payloads ──────────────────────────────────────────────────

def _make_weather_payload(daily_precip_values: list[float]) -> dict:
    """Build a weather payload with configurable per-day precipitation."""
    return {
        "location": {"latitude": 31.55, "longitude": 74.34},
        "current": {
            "temperature_c": 30.0,
            "humidity_pct": 55.0,
            "precipitation_mm": 0.0,
            "wind_speed_kmh": 10.0,
        },
        "forecast_days": [
            {
                "date": f"2026-06-{15 + i:02d}",
                "temp_max_c": 35.0,
                "temp_min_c": 25.0,
                "precipitation_sum_mm": p,
                "dominant_wind_dir_deg": 180,
            }
            for i, p in enumerate(daily_precip_values)
        ],
    }


SOIL_PAYLOAD: dict = {
    "location": {"latitude": 31.55, "longitude": 74.34},
    "period": {"start": "2026-06-08", "end": "2026-06-14"},
    "daily_data": [
        {
            "date": f"2026-06-{8 + i:02d}",
            "t2m_c": 32.0,
            "t2m_max_c": 36.0,
            "t2m_min_c": 27.0,
            "rh2m_pct": 50.0,
            "gwetroot": 0.45,
            "gwetprof": 0.50,
            "precip_mm": 1.0,
        }
        for i in range(7)
    ],
    "averages": {
        "t2m_c": 32.0,
        "t2m_max_c": 36.0,
        "t2m_min_c": 27.0,
        "rh2m_pct": 50.0,
        "gwetroot": 0.45,
        "gwetprof": 0.50,
        "precip_mm": 1.0,
    },
}


def _build_mock_session(weather_payload: dict, soil_payload: dict) -> AsyncMock:
    """Return a mock MCP ClientSession whose call_tool returns canned data."""
    mock_session = AsyncMock()

    async def _call_tool(name: str, arguments: dict):
        result = MagicMock()
        if name == "get_weather":
            text_content = MagicMock()
            text_content.text = json.dumps(weather_payload)
            result.content = [text_content]
        elif name == "get_soil":
            text_content = MagicMock()
            text_content.text = json.dumps(soil_payload)
            result.content = [text_content]
        else:
            raise ValueError(f"Unknown tool: {name}")
        return result

    mock_session.call_tool = _call_tool
    return mock_session


# ── Test runner ──────────────────────────────────────────────────────

async def run_scenario(
    label: str,
    disease_type: str,
    vision_confidence: float,
    daily_precip: list[float],
    expected_trigger: bool,
) -> bool:
    """Run one scenario and return True if the assertion passes."""
    print(f"\n{SEPARATOR}")
    print(f"  SCENARIO: {label}")
    print(SEPARATOR)

    weather_payload = _make_weather_payload(daily_precip)
    mock_session = _build_mock_session(weather_payload, SOIL_PAYLOAD)

    # Inject the mock session into the module
    original_session = conditions_module._mcp_session
    conditions_module._mcp_session = mock_session

    try:
        agent = ConditionsAgent()
        result = await agent.fetch_environmental_risk(
            disease_type=disease_type,
            vision_confidence=vision_confidence,
            latitude=31.55,
            longitude=74.34,
        )

        print(f"  Disease:     {disease_type}")
        print(f"  Confidence:  {vision_confidence}")
        total_rain = sum(daily_precip)
        print(f"  7-day rain:  {total_rain:.1f}mm")
        print(f"  Result:      {json.dumps(result, indent=4)}")

        assert result["trigger_met"] is expected_trigger, (
            f"Expected trigger_met={expected_trigger}, got {result['trigger_met']}"
        )
        assert isinstance(result["weather_summary"], str) and len(result["weather_summary"]) > 0
        assert isinstance(result["soil_summary"], str) and len(result["soil_summary"]) > 0
        assert isinstance(result["trigger_reason"], str) and len(result["trigger_reason"]) > 0

        print(f"\n  [PASS]  trigger_met = {result['trigger_met']} (expected {expected_trigger})")
        return True

    except AssertionError as ae:
        print(f"\n  [FAIL]  {ae}")
        return False
    except Exception as exc:
        print(f"\n  [FAIL]  {type(exc).__name__}: {exc}")
        return False
    finally:
        conditions_module._mcp_session = original_session


async def main():
    print("\nAgroSentinel - Conditions Agent Test Suite")
    print("Using mocked MCP tool responses\n")

    results: list[tuple[str, bool]] = []

    # Scenario 1: early_blight + high rainfall + high confidence → True
    ok = await run_scenario(
        label="early_blight / high rain / high confidence → trigger_met=True",
        disease_type="early_blight",
        vision_confidence=0.85,
        daily_precip=[3.0, 2.5, 1.0, 2.0, 1.5, 0.5, 1.0],  # total = 11.5mm > 10.0
        expected_trigger=True,
    )
    results.append(("early_blight HIGH rain + HIGH conf", ok))

    # Scenario 2: late_blight + low rainfall + high confidence → False
    ok = await run_scenario(
        label="late_blight / low rain / high confidence → trigger_met=False",
        disease_type="late_blight",
        vision_confidence=0.90,
        daily_precip=[1.0, 0.5, 0.0, 1.0, 0.5, 0.0, 0.5],  # total = 3.5mm < 10.0
        expected_trigger=False,
    )
    results.append(("late_blight LOW rain + HIGH conf", ok))

    # Scenario 3: tylcv + confidence > 0.85 → True
    ok = await run_scenario(
        label="tylcv / confidence 0.90 → trigger_met=True",
        disease_type="tylcv",
        vision_confidence=0.90,
        daily_precip=[0.0] * 7,  # rainfall irrelevant for TYLCV
        expected_trigger=True,
    )
    results.append(("tylcv HIGH conf", ok))

    # Scenario 4: tylcv + confidence <= 0.85 → False
    ok = await run_scenario(
        label="tylcv / confidence 0.80 → trigger_met=False",
        disease_type="tylcv",
        vision_confidence=0.80,
        daily_precip=[0.0] * 7,
        expected_trigger=False,
    )
    results.append(("tylcv LOW conf", ok))

    # ── Summary ──────────────────────────────────────────────────────
    print(f"\n{SEPARATOR}")
    print("  SUMMARY")
    print(SEPARATOR)
    all_passed = True
    for name, passed in results:
        status = "PASS" if passed else "FAIL"
        print(f"  {status}  {name}")
        if not passed:
            all_passed = False
    print(SEPARATOR)

    if not all_passed:
        print("\nSome tests FAILED.")
        sys.exit(1)

    print("\nAll 4 scenarios passed.")


if __name__ == "__main__":
    asyncio.run(main())
