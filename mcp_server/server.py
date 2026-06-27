"""
AgroSentinel - MCP Server Implementation

Exposes environmental lookup tools (weather and soil) via the Model Context
Protocol using the official Python MCP SDK.  Tools are registered with full
JSON-Schema parameter definitions so that any MCP client can discover and
invoke them without out-of-band documentation.

Registered Tools:
    get_weather  – 7-day forecast + current snapshot from Open-Meteo
    get_soil     – 7-day soil/climate parameters from NASA POWER

Transport: Stdio (stdin / stdout).  All logging MUST go to stderr to avoid
corrupting the MCP message stream.
"""

import asyncio
import json
import logging
import sys
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

from mcp_server.tools.weather import fetch_weather_report
from mcp_server.tools.soil import fetch_soil_report

# Force all log output to stderr so stdout stays clean for MCP framing
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)

# ── MCP Server instance ──────────────────────────────────────────────
server = Server("agrosentinel-env-server")


# ── Tool Discovery ───────────────────────────────────────────────────
@server.list_tools()
async def handle_list_tools() -> list[Tool]:
    """
    Advertises the two environmental lookup tools to any connected MCP client.
    Each tool definition includes a JSON-Schema description of its inputs.
    """
    return [
        Tool(
            name="get_weather",
            description=(
                "Fetch current atmospheric conditions and a 7-day daily "
                "rainfall forecast for a GPS coordinate.  Returns temperature, "
                "humidity, precipitation, wind speed (current), plus per-day "
                "max/min temps, precipitation totals, and dominant wind "
                "direction.  Data source: Open-Meteo (no API key required)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "latitude": {
                        "type": "number",
                        "description": "Latitude (-90 to 90).",
                    },
                    "longitude": {
                        "type": "number",
                        "description": "Longitude (-180 to 180).",
                    },
                },
                "required": ["latitude", "longitude"],
            },
        ),
        Tool(
            name="get_soil",
            description=(
                "Fetch 7-day soil and near-surface climate parameters for a "
                "GPS coordinate.  Returns daily root-zone soil wetness, "
                "profile moisture, corrected precipitation, 2-meter "
                "temperature (mean/max/min), and relative humidity.  Also "
                "includes period averages.  Data source: NASA POWER (AG "
                "community, ~0.5° resolution)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "latitude": {
                        "type": "number",
                        "description": "Latitude (-90 to 90).",
                    },
                    "longitude": {
                        "type": "number",
                        "description": "Longitude (-180 to 180).",
                    },
                },
                "required": ["latitude", "longitude"],
            },
        ),
    ]


# ── Tool Execution ───────────────────────────────────────────────────
@server.call_tool()
async def handle_call_tool(
    name: str,
    arguments: dict[str, Any] | None,
) -> list[TextContent]:
    """
    Dispatches an MCP tool-call request to the appropriate handler function
    and returns the result as serialised JSON text.

    Args:
        name:      Registered tool name ("get_weather" or "get_soil").
        arguments: Dict matching the tool's inputSchema.

    Returns:
        A single-element list containing a TextContent with JSON payload.

    Raises:
        ValueError: if arguments are missing or the tool name is unknown.
    """
    if not arguments:
        raise ValueError("Tool arguments are required.")

    latitude = float(arguments["latitude"])
    longitude = float(arguments["longitude"])

    if name == "get_weather":
        logger.info("Tool get_weather called for (%.4f, %.4f)", latitude, longitude)
        result = await fetch_weather_report(latitude, longitude)

    elif name == "get_soil":
        logger.info("Tool get_soil called for (%.4f, %.4f)", latitude, longitude)
        result = await fetch_soil_report(latitude, longitude)

    else:
        raise ValueError(f"Unknown tool: {name}")

    return [TextContent(type="text", text=json.dumps(result, indent=2))]


# ── Stdio entrypoint ─────────────────────────────────────────────────
async def main():
    """Launches the MCP server over the Stdio transport channel."""
    logger.info("Starting AgroSentinel MCP server (stdio transport)…")
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


if __name__ == "__main__":
    asyncio.run(main())
