"""
AgroSentinel - Orchestrator Agent

This module coordinates the multi-agent workflow using Google Agent Development Kit (ADK).
Instead of plain function calls, it utilizes ADK's agent orchestration classes 
(e.g., SequentialAgent, LlmAgent, or custom Orchestration loops) to manage and pass 
context between specialized agents.

Workflow:
1. Initialize specialist agents (Vision, Conditions, Advisory, Claims).
2. Execute Vision Agent to get diagnosis and confidence.
3. Execute Conditions Agent to get environmental risk and metrics.
4. Execute Advisory Agent to construct treatment guidelines.
5. Execute Claims Agent to draft an insurance claim if confidence and risk thresholds are crossed.
"""

import os
import logging
from pathlib import Path

from google.adk.agents import LlmAgent, SequentialAgent

logger = logging.getLogger(__name__)


class Orchestrator:
    """
    Main Orchestrator Agent that manages the workflow of diagnosing disease,
    gathering weather/soil reports, compiling advisory text, and drafting claims.
    """

    def __init__(self):
        self.prompt_path = Path(__file__).parent / "prompts" / "orchestrator.md"
        self.system_instruction = self._load_prompt()
        logger.info("Orchestrator Agent initialized.")

        # Initialize the ADK Agent coordinates
        # self.adk_orchestrator = SequentialAgent(agents=[...])

    def _load_prompt(self) -> str:
        """
        Loads the system prompt from the corresponding markdown file.
        """
        if not self.prompt_path.exists():
            logger.error(f"Prompt file not found at {self.prompt_path}")
            return "You are the Orchestrator coordinating agricultural disease diagnoses."
        
        with open(self.prompt_path, "r", encoding="utf-8") as f:
            return f.read()

    async def execute_workflow(self, image_bytes: bytes, content_type: str, latitude: float, longitude: float) -> dict:
        """
        Executes the sequential multi-agent logic.

        Args:
            image_bytes (bytes): Validated crop image payload.
            content_type (str): MIME type of the crop image.
            latitude (float): Validated GPS latitude.
            longitude (float): Validated GPS longitude.

        Returns:
            dict: Structured result containing:
                  - diagnosis (str)
                  - confidence (float)
                  - weather (dict)
                  - soil (dict)
                  - advisory_text (str)
                  - insurance_claim_draft (dict or None)
        """
        logger.info(f"Starting orchestration workflow for location: ({latitude}, {longitude})")

        # 1. Invoke Vision Agent (image diagnosis)
        # vision_response = await self.vision_agent.run(image_bytes, content_type)

        # 2. Invoke Conditions Agent (weather and soil query)
        # conditions_response = await self.conditions_agent.run(latitude, longitude)

        # 3. Invoke Advisory Agent (treatment recommendations)
        # advisory_response = await self.advisory_agent.run(vision_response, conditions_response)

        # 4. Invoke Claims Agent (gated insurance claim creation)
        # claim_response = await self.claims_agent.run(vision_response, conditions_response)

        # Dummy return value representing the orchestrated pipeline output schema
        return {
            "disease_report": {
                "diagnosis": "Healthy / Placeholder",
                "confidence": 0.95,
                "symptoms": ["Green leaves", "No spots"],
            },
            "environmental_report": {
                "temperature_c": 24.5,
                "relative_humidity_pct": 65.0,
                "soil_moisture_m3_m3": 0.28,
                "soil_temperature_c": 22.0,
                "environmental_risk_score": 0.35,
            },
            "advisory": {
                "plain_language_treatment": "No diseases found. Continue standard watering patterns.",
            },
            "insurance_claim": None
        }
