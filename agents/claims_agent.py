"""
AgroSentinel - Claims Agent

This agent is responsible for drafting structured insurance claims for tomato smallholders. 
It operates strictly as a read-only drafting tool and never submits claims autonomously.
"""

import logging
import uuid
from datetime import datetime, timezone
import asyncio
from pathlib import Path
from google import genai
from google.genai import errors

import os

logger = logging.getLogger(__name__)

# Module-level client instance (same pattern as vision/advisory agents)
_client: genai.Client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
)
MODEL_NAME = "gemini-3.5-flash"

_PROMPT_PATH = Path(__file__).parent / "prompts" / "claims_agent.md"
_SYSTEM_INSTRUCTION = "You write a brief, formal claim narrative for a crop insurance draft."
if _PROMPT_PATH.exists():
    with open(_PROMPT_PATH, "r", encoding="utf-8") as fh:
        _SYSTEM_INSTRUCTION = fh.read().strip()

GENERATION_CONFIG = {
    "system_instruction": _SYSTEM_INSTRUCTION,
    "temperature": 0.2,
}

async def draft_claim(
    diagnosis_report: dict, 
    conditions_report: dict, 
    farmer_id: str, 
    latitude: float, 
    longitude: float
) -> dict:
    """
    Drafts a structured insurance claim given a diagnosis and environmental trigger.
    """
    disease = diagnosis_report.get("disease", "Unknown")
    confidence = diagnosis_report.get("confidence", 0.0)
    trigger_reason = conditions_report.get("trigger_reason", "Trigger condition met.")

    prompt_text = (
        f"Disease: {disease}\n"
        f"Confidence: {confidence}\n"
        f"Trigger Reason: {trigger_reason}\n"
        f"Location: {latitude}, {longitude}\n"
    )

    narrative = ""
    max_retries = 2
    base_backoff = 1.5

    for attempt in range(max_retries + 1):
        try:
            response = await _client.aio.models.generate_content(
                model=MODEL_NAME,
                contents=prompt_text,
                config=GENERATION_CONFIG,
            )
            narrative = response.text.strip()
            break
        except (errors.ServerError, errors.ClientError) as e:
            is_429 = isinstance(e, errors.ClientError) and getattr(e, "code", None) == 429
            if attempt < max_retries and (isinstance(e, errors.ServerError) or is_429):
                sleep_time = base_backoff * (2 ** attempt)
                logger.warning("LLM API error (attempt %d): %s. Retrying in %ss...", attempt + 1, e, sleep_time)
                await asyncio.sleep(sleep_time)
            else:
                logger.error("LLM call failed after retries: %s", e)
                # Deterministic fallback
                narrative = f"Claim drafted for {disease} (confidence {confidence}) based on trigger: {trigger_reason}. Pending farmer confirmation."
                break
        except Exception as e:
            logger.error("Unexpected LLM error: %s", e)
            narrative = f"Claim drafted for {disease} (confidence {confidence}) based on trigger: {trigger_reason}. Pending farmer confirmation."
            break

    # Build the deterministic output shape
    return {
        "claim_id": str(uuid.uuid4()),
        "status": "draft_pending_confirmation",
        "drafted_at": datetime.now(timezone.utc).isoformat(),
        "disease": disease,
        "confidence": confidence,
        "trigger_reason": trigger_reason,
        "location": {"latitude": latitude, "longitude": longitude},
        "farmer_id": farmer_id,
        "requires_farmer_confirmation": True,
        "claim_narrative": narrative,
    }


class ClaimsAgent:
    """
    Agent responsible for compiling structured insurance claim drafts under strict safety parameters.
    """

    def __init__(self):
        logger.info("Claims Agent initialized.")

    async def draft_claim(
        self, 
        farmer_id: str, 
        latitude: float, 
        longitude: float, 
        diagnosis_report: dict, 
        conditions_report: dict
    ) -> dict:
        """
        Wrapper to ensure compatibility with existing orchestrator stubs.
        """
        # Call the top-level function using strictly keyword arguments
        return await draft_claim(
            diagnosis_report=diagnosis_report,
            conditions_report=conditions_report,
            farmer_id=farmer_id,
            latitude=latitude,
            longitude=longitude
        )
