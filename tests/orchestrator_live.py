import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.WARNING) # Reduce noise to see final JSON clearly

# Force UTF-8 stdout on Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Ensure project root is on the import path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.orchestrator import Orchestrator
import httpx
from contextlib import AsyncExitStack
import mcp_server.tools.weather as weather
import mcp_server.tools.soil as soil
import agents.conditions_agent as conditions_agent

async def main():
    print("\nAgroSentinel - Live Orchestrator Test")
    print("Full unmocked pipeline\n")

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("[ERROR] GEMINI_API_KEY not set. Cannot run live API tests.")
        sys.exit(1)

    _DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "sample_images"
    image_filename = "0012b9d2-2130-4a06-a834-b1f3af34f57e___RS_Erly.B 8389.JPG"
    image_path = _DATA_DIR / image_filename
    
    if not image_path.exists():
        print(f"[ERROR] Sample image not found: {image_path}")
        sys.exit(1)

    image_bytes = image_path.read_bytes()
    content_type = "image/jpeg"
    latitude = -1.2921
    longitude = 36.8219
    farmer_id = "FARMER-LIVE-123"

    orchestrator = Orchestrator()

    print("Connecting to MCP session and initializing HTTP clients for real conditions data...")
    async with AsyncExitStack() as stack:
        weather.http_client = await stack.enter_async_context(httpx.AsyncClient(timeout=weather._TIMEOUT))
        soil.http_client = await stack.enter_async_context(httpx.AsyncClient(timeout=soil._TIMEOUT))
        await conditions_agent.connect()
        stack.push_async_callback(conditions_agent.disconnect)
        
        retries = 2
        for attempt in range(retries + 1):
            try:
                print(f"Executing workflow (attempt {attempt + 1})...")
                result = await orchestrator.execute_workflow(
                    image_bytes=image_bytes,
                    content_type=content_type,
                    latitude=latitude,
                    longitude=longitude,
                    farmer_id=farmer_id
                )
                
                # Simple check to see if we hit rate limits in Advisory or Claims
                # If so, retry to get actual model output.
                advisory = result.get("advisory", {}).get("plain_language_treatment", "")
                if "We're having trouble" in advisory and attempt < retries:
                    print("Hit Advisory rate limit fallback. Waiting 10s and retrying...")
                    await asyncio.sleep(10)
                    continue
                    
                claim = result.get("insurance_claim")
                if claim and "We're having trouble" in claim.get("claim_narrative", "") and attempt < retries:
                    print("Hit Claims rate limit fallback. Waiting 10s and retrying...")
                    await asyncio.sleep(10)
                    continue

                # Check if Vision rate limited to "unclear" (if our model discretion logic says "unclear" with 0.0 confidence)
                disease = result.get("disease_report", {}).get("disease")
                confidence = result.get("disease_report", {}).get("confidence", 0.0)
                if disease == "unclear" and confidence == 0.0 and attempt < retries:
                    print("Hit Vision Agent 503 fallback (unclear/0.0). Waiting 10s and retrying...")
                    await asyncio.sleep(10)
                    continue

                print("\nFull compiled response:")
                print(json.dumps(result, indent=2))
                break
            except Exception as e:
                if attempt < retries:
                    print(f"Exception encountered: {e}. Waiting 10s and retrying...")
                    await asyncio.sleep(10)
                else:
                    print(f"Failed after {retries} retries: {e}")
                    raise

if __name__ == "__main__":
    asyncio.run(main())
