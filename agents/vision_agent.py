"""
AgroSentinel - Vision Agent

Diagnoses tomato plant diseases from a single photo using the Gemini API
with structured JSON output and thinking capabilities.

Architecture:
    - Module-level ``genai.Client`` instance for connection pooling.
    - Single-turn stateless requests: each ``diagnose()`` call sends the
      system instruction + one image Part + one text prompt.  No
      conversation history is maintained between calls.
    - Structured output enforced via ``response_schema`` +
      ``response_mime_type="application/json"``.
    - ``thinking_config(thinking_level=MEDIUM)`` as validated in AI Studio.

System instructions are loaded from agents/prompts/vision_agent.md.
"""

import asyncio
import json
import logging
import os
from pathlib import Path

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

# ── Model identifier (must match the AI Studio validated export) ──────
MODEL_NAME = "gemini-3.5-flash"

# ── Structured output schema (exact copy from AI Studio export) ───────
STRUCTURED_OUTPUT_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "disease": {
            "type": "string",
            "enum": [
                "early_blight",
                "late_blight",
                "tylcv",
                "healthy",
                "unclear",
            ],
        },
        "confidence": {
            "type": "number",
        },
        "visual_evidence": {
            "type": "string",
        },
    },
    "required": [
        "disease",
        "confidence",
        "visual_evidence",
    ],
    "propertyOrdering": [
        "disease",
        "confidence",
        "visual_evidence",
    ],
}

# ── Graceful-degradation fallback ─────────────────────────────────────
_FALLBACK_RESPONSE: dict = {
    "disease": "unclear",
    "confidence": 0.0,
    "visual_evidence": "Unable to process image",
}

# ── Load system instruction from the prompt file ──────────────────────
_PROMPT_PATH = Path(__file__).parent / "prompts" / "vision_agent.md"


def _load_system_instruction() -> str:
    """Read the validated system prompt from disk."""
    if not _PROMPT_PATH.exists():
        logger.error("Prompt file not found at %s", _PROMPT_PATH)
        return (
            "You are a plant pathologist diagnosing tomato plant diseases. "
            "Output strict JSON with keys: disease, confidence, visual_evidence."
        )
    with open(_PROMPT_PATH, "r", encoding="utf-8") as fh:
        return fh.read()


_SYSTEM_INSTRUCTION: str = _load_system_instruction()

# ── Module-level Gemini client (reused across all requests) ───────────
_client: genai.Client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
)

# ── Generation config (exact copy from AI Studio validated export) ────
GENERATION_CONFIG = types.GenerateContentConfig(
    thinking_config=types.ThinkingConfig(thinking_level="MEDIUM"),
    response_mime_type="application/json",
    response_schema=STRUCTURED_OUTPUT_SCHEMA,
    system_instruction=_SYSTEM_INSTRUCTION,
)


# =====================================================================
#  Public async API
# =====================================================================

async def diagnose(image_bytes: bytes, mime_type: str) -> dict:
    """
    Diagnose a tomato plant disease from a single image.

    This is a **stateless single-turn** call: the system instruction +
    one image Part + one text prompt are sent together, with no prior
    conversation history.  Every call is independent.

    Args:
        image_bytes: Raw image bytes (JPEG/PNG).
        mime_type:   MIME type of the image (e.g. ``"image/jpeg"``).

    Returns:
        dict with keys ``disease``, ``confidence``, ``visual_evidence``.
        On any error, returns the graceful fallback instead of raising.
    """
    max_retries = 2
    for attempt in range(max_retries + 1):
        try:
            response = await _client.aio.models.generate_content(
                model=MODEL_NAME,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                    "Diagnose this tomato plant.",
                ],
                config=GENERATION_CONFIG,
            )

            result: dict = json.loads(response.text)

            # Structural sanity check: ensure all required keys are present
            if not all(k in result for k in ("disease", "confidence", "visual_evidence")):
                logger.warning(
                    "Gemini response missing required keys: %s", result
                )
                return dict(_FALLBACK_RESPONSE)

            return result

        except (genai.errors.ServerError, genai.errors.ClientError) as exc:
            # ClientError has code attribute; check if it is 429. ServerError covers 500, 503.
            is_transient = isinstance(exc, genai.errors.ServerError) or (
                isinstance(exc, genai.errors.ClientError) and getattr(exc, "code", None) == 429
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
            
            logger.exception("Vision Agent diagnose() failed on retry or non-transient error.")
            return dict(_FALLBACK_RESPONSE)
        except Exception:
            logger.exception("Vision Agent diagnose() failed due to unexpected error.")
            return dict(_FALLBACK_RESPONSE)


# =====================================================================
#  Backward-compatible class wrapper
# =====================================================================

class VisionAgent:
    """
    Agent responsible for analyzing plant leaf images to diagnose
    disease status.  Wraps the module-level ``diagnose()`` function
    for backward compatibility with the Orchestrator.
    """

    def __init__(self) -> None:
        self.prompt_path = _PROMPT_PATH
        self.system_instruction = _SYSTEM_INSTRUCTION
        logger.info("Vision Agent initialized.")

    async def analyze_image(self, image_bytes: bytes, content_type: str) -> dict:
        """
        Processes image payload to determine plant disease.

        Args:
            image_bytes: Raw image file payload.
            content_type: MIME type of the uploaded file (e.g. image/jpeg).

        Returns:
            dict matching the structured output schema:
                disease, confidence, visual_evidence.
        """
        return await diagnose(image_bytes=image_bytes, mime_type=content_type)
