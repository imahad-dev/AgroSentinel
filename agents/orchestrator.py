"""
AgroSentinel - Orchestrator Agent

Coordinates the multi-agent diagnostic workflow using deterministic Python
control flow. Each specialist agent (Vision, Conditions, Advisory, Claims)
is called sequentially with explicit if/else branching based on diagnosis
results and trigger conditions.

No LLM-driven orchestration — all routing decisions are plain Python.
"""

import logging

from agents.vision_agent import VisionAgent
from agents.conditions_agent import ConditionsAgent
from agents.advisory_agent import AdvisoryAgent
from agents.claims_agent import ClaimsAgent

logger = logging.getLogger(__name__)


class Orchestrator:
    """
    Deterministic pipeline coordinator. Routes data between four specialist
    agents based on the Vision Agent's diagnosis and the Conditions Agent's
    trigger flag. Contains zero threshold logic of its own.
    """

    def __init__(self):
        self.vision_agent = VisionAgent()
        self.conditions_agent = ConditionsAgent()
        self.advisory_agent = AdvisoryAgent()
        self.claims_agent = ClaimsAgent()
        logger.info("Orchestrator initialized.")

    async def execute_workflow(
        self,
        image_bytes: bytes,
        content_type: str,
        latitude: float,
        longitude: float,
        farmer_id: str,
    ) -> dict:
        """
        Executes the sequential multi-agent pipeline.

        Args:
            image_bytes: Validated crop image payload.
            content_type: MIME type of the crop image.
            latitude: Validated GPS latitude.
            longitude: Validated GPS longitude.
            farmer_id: Unique policyholder/farmer ID.

        Returns:
            dict with keys: disease_report, environmental_report,
            advisory, insurance_claim.
        """
        logger.info("Starting orchestration workflow for location: (%s, %s)", latitude, longitude)

        # 1. Vision Agent — always runs
        diagnosis_report = await self.vision_agent.analyze_image(
            image_bytes=image_bytes,
            content_type=content_type,
        )
        disease_raw = diagnosis_report.get("disease")
        if disease_raw is not None:
            disease = str(disease_raw).strip().lower()
        else:
            disease = "unclear"

        SUPPORTED_DISEASES = {"early_blight", "late_blight", "tylcv", "healthy", "unclear"}
        if disease not in SUPPORTED_DISEASES:
            logger.warning("Unrecognized disease label '%s', falling back to 'unclear'", disease)
            disease = "unclear"

        # 2. Branch: healthy/unclear → skip Conditions and Claims entirely
        if disease in ("healthy", "unclear"):
            advisory_result = await self.advisory_agent.generate_advice(
                diagnosis_report=diagnosis_report,
                conditions_report={},
            )
            return {
                "disease_report": {
                    "disease": diagnosis_report.get("disease"),
                    "confidence": diagnosis_report.get("confidence"),
                    "visual_evidence": diagnosis_report.get("visual_evidence"),
                },
                "environmental_report": None,
                "advisory": {
                    "plain_language_treatment": advisory_result.get("plain_language_treatment"),
                },
                "insurance_claim": None,
            }

        # 3. Diseased path → Conditions Agent (uses existing MCP session)
        conditions_report = await self.conditions_agent.fetch_environmental_risk(
            disease_type=disease,
            vision_confidence=diagnosis_report.get("confidence", 0.0),
            latitude=latitude,
            longitude=longitude,
        )

        # 4. Advisory Agent — with real conditions summary
        advisory_result = await self.advisory_agent.generate_advice(
            diagnosis_report=diagnosis_report,
            conditions_report=conditions_report,
        )

        # 5. Claims Agent — only if Conditions Agent decided trigger_met=True
        insurance_claim = None
        if conditions_report.get("trigger_met") is True:
            insurance_claim = await self.claims_agent.draft_claim(
                farmer_id=farmer_id,
                latitude=latitude,
                longitude=longitude,
                diagnosis_report=diagnosis_report,
                conditions_report=conditions_report,
            )

        return {
            "disease_report": {
                "disease": diagnosis_report.get("disease"),
                "confidence": diagnosis_report.get("confidence"),
                "visual_evidence": diagnosis_report.get("visual_evidence"),
            },
            "environmental_report": conditions_report,
            "advisory": {
                "plain_language_treatment": advisory_result.get("plain_language_treatment"),
            },
            "insurance_claim": insurance_claim,
        }
