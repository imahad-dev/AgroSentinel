"""
AgroSentinel - Conditions Agent

Connects to the local MCP server as an MCP **client** over stdio transport
to query live weather (Open-Meteo) and soil (NASA POWER) data for a given
GPS coordinate.  Then applies disease-specific trigger logic to decide
whether environmental conditions warrant an insurance claim draft.

Connection Lifecycle:
    The MCP subprocess and session are started once (via ``connect()``) and
    reused across all incoming requests.  ``disconnect()`` tears them down.
    Both are wired into FastAPI's lifespan context manager in api/main.py,
    matching the pattern already used for the httpx.AsyncClient instances.

System instructions are loaded from agents/prompts/conditions_agent.md.
"""

import json
import logging
import os
import sys
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

logger = logging.getLogger(__name__)

# ── Project root (used as cwd for the MCP subprocess) ────────────────
_BASE_DIR = str(Path(__file__).resolve().parent.parent)

# ── Persistent MCP connection state ──────────────────────────────────
# Populated by connect(), torn down by disconnect().
# AsyncExitStack guarantees all registered cleanups run even if one raises.
_mcp_session: ClientSession | None = None
_exit_stack: AsyncExitStack | None = None

# ── Graceful-degradation fallback ────────────────────────────────────
_FALLBACK_RESPONSE: dict = {
    "weather_summary": "Unavailable",
    "soil_summary": "Unavailable",
    "trigger_met": False,
    "trigger_reason": "Unable to retrieve live conditions data",
}


# =====================================================================
#  Connection lifecycle (called from FastAPI lifespan)
# =====================================================================

async def connect() -> None:
    """
    Spawn the MCP server subprocess and establish a persistent
    ``ClientSession`` that will be reused for every tool call.

    Uses ``AsyncExitStack`` to register both the stdio transport and
    the session context managers.  If ``session.initialize()`` raises
    mid-connect, the stack tears down the stdio subprocess automatically.

    Raises RuntimeError if already connected (prevents subprocess leak).
    """
    global _mcp_session, _exit_stack

    if _mcp_session is not None:
        logger.warning("connect() called while already connected — ignoring.")
        return

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server.server"],
        cwd=_BASE_DIR,
    )

    stack = AsyncExitStack()
    try:
        read_stream, write_stream = await stack.enter_async_context(
            stdio_client(params)
        )
        session = await stack.enter_async_context(
            ClientSession(read_stream, write_stream)
        )
        await session.initialize()
    except BaseException:
        # If anything fails mid-setup, unwind whatever was registered
        await stack.aclose()
        raise

    _exit_stack = stack
    _mcp_session = session

    logger.info("MCP client session established (pid: conditions_agent).")


async def disconnect() -> None:
    """
    Cleanly shut down the MCP session and the subprocess.

    ``AsyncExitStack.aclose()`` guarantees that both the session and
    the stdio transport are torn down, even if one cleanup raises.
    """
    global _mcp_session, _exit_stack

    if _exit_stack is not None:
        await _exit_stack.aclose()

    _mcp_session = None
    _exit_stack = None

    logger.info("MCP client session closed.")


# =====================================================================
#  Core agent class
# =====================================================================

class ConditionsAgent:
    """
    Evaluates environmental conditions for a diagnosed disease by querying
    live weather and soil data through the MCP protocol and applying
    disease-specific trigger thresholds.
    """

    def __init__(self) -> None:
        self.prompt_path = Path(__file__).parent / "prompts" / "conditions_agent.md"
        self.system_instruction = self._load_prompt()
        logger.info("Conditions Agent initialized.")

    def _load_prompt(self) -> str:
        """Loads the system prompt from the corresponding markdown file."""
        if not self.prompt_path.exists():
            logger.error("Prompt file not found at %s", self.prompt_path)
            return "You are an agricultural analyst evaluating environmental conditions."
        with open(self.prompt_path, "r", encoding="utf-8") as fh:
            return fh.read()

    # -----------------------------------------------------------------
    #  Public interface
    # -----------------------------------------------------------------

    async def fetch_environmental_risk(
        self,
        disease_type: str,
        vision_confidence: float,
        latitude: float,
        longitude: float,
    ) -> dict:
        """
        Retrieve weather and soil metrics via the MCP server, then apply
        disease-specific trigger logic.

        Args:
            disease_type:     One of "early_blight", "late_blight", "tylcv",
                              or any other classification label.
            vision_confidence: Confidence score (0-1) from the Vision Agent.
            latitude:         GPS latitude  (-90 to 90).
            longitude:        GPS longitude (-180 to 180).

        Returns:
            dict with keys:
                weather_summary  – short textual summary
                soil_summary     – short textual summary
                trigger_met      – bool
                trigger_reason   – one-sentence explanation
        """
        if _mcp_session is None:
            logger.error("MCP session not available — returning fallback.")
            return dict(_FALLBACK_RESPONSE)

        # ── Fetch weather data ───────────────────────────────────────
        try:
            weather_result = await _mcp_session.call_tool(
                "get_weather",
                {"latitude": latitude, "longitude": longitude},
            )
            weather_data: dict = json.loads(weather_result.content[0].text)
        except Exception:
            logger.exception("Failed to retrieve weather data from MCP server.")
            return dict(_FALLBACK_RESPONSE)

        # ── Fetch soil data ──────────────────────────────────────────
        try:
            soil_result = await _mcp_session.call_tool(
                "get_soil",
                {"latitude": latitude, "longitude": longitude},
            )
            soil_data: dict = json.loads(soil_result.content[0].text)
        except Exception:
            logger.exception("Failed to retrieve soil data from MCP server.")
            return dict(_FALLBACK_RESPONSE)

        # ── Build summaries ──────────────────────────────────────────
        weather_summary = self._summarise_weather(weather_data)
        soil_summary = self._summarise_soil(soil_data)

        # ── Trigger logic ────────────────────────────────────────────
        trigger_met, trigger_reason = self._evaluate_trigger(
            disease_type, vision_confidence, weather_data,
        )

        return {
            "weather_summary": weather_summary,
            "soil_summary": soil_summary,
            "trigger_met": trigger_met,
            "trigger_reason": trigger_reason,
        }

    # -----------------------------------------------------------------
    #  Internal helpers
    # -----------------------------------------------------------------

    @staticmethod
    def _summarise_weather(data: dict) -> str:
        """One-line human-readable weather snapshot."""
        current = data.get("current", {})
        temp = current.get("temperature_c", "?")
        hum = current.get("humidity_pct", "?")
        precip = current.get("precipitation_mm", "?")

        forecast_days = data.get("forecast_days", [])
        total_rain = sum(
            d.get("precipitation_sum_mm", 0) or 0
            for d in forecast_days
        )
        return (
            f"Current: {temp}°C, {hum}% RH, {precip}mm precip. "
            f"7-day forecast rainfall: {total_rain:.1f}mm."
        )

    @staticmethod
    def _summarise_soil(data: dict) -> str:
        """One-line human-readable soil snapshot."""
        avgs = data.get("averages", {})
        root_wet = avgs.get("gwetroot", "?")
        prof_wet = avgs.get("gwetprof", "?")
        rh = avgs.get("rh2m_pct", "?")
        return (
            f"7-day avg root-zone wetness: {root_wet}, "
            f"profile moisture: {prof_wet}, RH: {rh}%."
        )

    @staticmethod
    def _evaluate_trigger(
        disease_type: str,
        vision_confidence: float,
        weather_data: dict,
        rain_threshold_mm: float = None,
    ) -> tuple[bool, str]:
        """
        Apply disease-specific trigger rules.

        Args:
            rain_threshold_mm: Override for the 7-day rainfall threshold.
                               Defaults to the ``RAIN_THRESHOLD_MM`` env var
                               (read at call time, not import time).

        Returns:
            (trigger_met, trigger_reason)
        """
        if rain_threshold_mm is None:
            rain_threshold_mm = float(os.getenv("RAIN_THRESHOLD_MM", "10.0"))

        disease = disease_type.lower().strip()

        forecast_days = weather_data.get("forecast_days", [])
        total_rain_mm = sum(
            d.get("precipitation_sum_mm", 0) or 0
            for d in forecast_days
        )

        # ── Early Blight / Late Blight ───────────────────────────────
        if disease in ("early_blight", "late_blight"):
            confidence_ok = vision_confidence > 0.80
            rainfall_ok = total_rain_mm > rain_threshold_mm

            if confidence_ok and rainfall_ok:
                return True, (
                    f"{disease} detected (confidence {vision_confidence:.2f}) "
                    f"with 7-day rainfall {total_rain_mm:.1f}mm exceeding "
                    f"threshold {rain_threshold_mm}mm."
                )
            if not confidence_ok:
                return False, (
                    f"Vision confidence {vision_confidence:.2f} below 0.80 "
                    f"threshold for {disease}."
                )
            # confidence_ok but not rainfall_ok
            return False, (
                f"7-day rainfall {total_rain_mm:.1f}mm does not exceed "
                f"threshold {rain_threshold_mm}mm for {disease}."
            )

        # ── TYLCV ────────────────────────────────────────────────────
        if disease == "tylcv":
            if vision_confidence > 0.85:
                return True, (
                    f"TYLCV detected with high confidence ({vision_confidence:.2f}); "
                    f"no rainfall condition required."
                )
            return False, (
                f"Vision confidence {vision_confidence:.2f} below 0.85 "
                f"threshold for TYLCV."
            )

        # ── Unknown / uncovered disease ──────────────────────────────
        return False, f"Disease type '{disease_type}' is not a covered trigger condition."
