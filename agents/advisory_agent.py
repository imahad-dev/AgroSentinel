"""
AgroSentinel - Advisory Agent

This agent synthesizes plant pathology diagnosis with current weather and soil 
data to draft plain-language agricultural recommendations for smallholder farmers.

System instructions are loaded from agents/prompts/advisory_agent.md.
"""

import asyncio
import logging
import os
from pathlib import Path

from google import genai
from google.genai import errors

logger = logging.getLogger(__name__)

# Load system instruction from the prompt file
_PROMPT_PATH = Path(__file__).parent / "prompts" / "advisory_agent.md"


def _load_system_instruction() -> str:
    """Read the validated system prompt from disk."""
    if not _PROMPT_PATH.exists():
        logger.error("Prompt file not found at %s", _PROMPT_PATH)
        return "You are an agricultural extension officer providing practical advice to farmers."
    with open(_PROMPT_PATH, "r", encoding="utf-8") as fh:
        return fh.read()


_SYSTEM_INSTRUCTION: str = _load_system_instruction()

# Module-level Gemini client (reused across all requests)
_client: genai.Client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
)


async def generate_advice(disease: str, confidence: float, conditions_summary: str = "") -> str:
    """
    Stateless, single-turn call to generate treatment advice.
    """
    if not conditions_summary:
        conditions_summary = "not available"

    input_text = f"Disease: {disease}\nConfidence: {confidence}\nConditions Summary: {conditions_summary}"

    max_retries = 2
    for attempt in range(max_retries + 1):
        try:
            response = await _client.aio.models.generate_content(
                model="gemini-3.5-flash",
                contents=input_text,
                config=genai.types.GenerateContentConfig(
                    system_instruction=_SYSTEM_INSTRUCTION,
                )
            )
            return response.text
        except (errors.ServerError, errors.ClientError) as exc:
            is_transient = isinstance(exc, errors.ServerError) or (
                isinstance(exc, errors.ClientError) and getattr(exc, "code", None) == 429
            )
            if is_transient and attempt < max_retries:
                backoff_sec = 1.5 * (2 ** attempt)
                logger.warning(
                    "Transient Gemini API error (%s) encountered on attempt %d. Retrying in %.1fs...",
                    type(exc).__name__,
                    attempt + 1,
                    backoff_sec
                )
                await asyncio.sleep(backoff_sec)
                continue

            logger.exception("Advisory Agent generate_advice() failed on retry or non-transient error.")
            break
        except Exception:
            logger.exception("Advisory Agent generate_advice() failed due to unexpected error.")
            break

    return "We're having trouble generating advice right now — please consult a local agricultural extension office."


class AdvisoryAgent:
    """
    Agent responsible for translating scientific diagnosis and weather parameters 
    into actionable, farmer-friendly guidance.
    """

    def __init__(self):
        self.prompt_path = _PROMPT_PATH
        self.system_instruction = _SYSTEM_INSTRUCTION
        logger.info("Advisory Agent initialized.")

    async def generate_advice(self, diagnosis_report: dict, conditions_report: dict) -> dict:
        """
        Synthesizes advisory content.

        Args:
            diagnosis_report (dict): Output from the Vision Agent.
            conditions_report (dict): Output from the Conditions Agent.

        Returns:
            dict with keys: advice, plain_language_treatment.
        """
        disease = diagnosis_report.get("disease", "Unknown")
        confidence = diagnosis_report.get("confidence", 0.0)

        weather = conditions_report.get("weather_summary", "")
        soil = conditions_report.get("soil_summary", "")
        conditions_summary = f"{weather} {soil}".strip() if (weather or soil) else ""

        advice_text = await generate_advice(disease, confidence, conditions_summary)

        return {
            "advice": advice_text,
            "plain_language_treatment": advice_text,
        }
