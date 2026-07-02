import json
import pytest
from unittest.mock import AsyncMock, patch
import logging
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO)

from agents.orchestrator import Orchestrator
from agents.vision_agent import VisionAgent
from agents.conditions_agent import ConditionsAgent
from agents.advisory_agent import AdvisoryAgent
from agents.claims_agent import ClaimsAgent


@pytest.mark.asyncio
async def test_diseased_trigger_met():
    """Scenario (a): diseased + trigger_met=True → full pipeline including claim."""
    print("\n\n--- Scenario (a): Diseased + trigger_met=True ---")

    with patch.object(VisionAgent, "analyze_image", new_callable=AsyncMock, return_value={
        "disease": "early_blight",
        "confidence": 0.92,
        "visual_evidence": "Dark brown lesions with concentric rings.",
    }), patch.object(ConditionsAgent, "fetch_environmental_risk", new_callable=AsyncMock, return_value={
        "weather_summary": "Current: 24°C, 80% RH. 7-day forecast rainfall: 15.0mm.",
        "soil_summary": "7-day avg root-zone wetness: 0.8, profile moisture: 0.6, RH: 85%.",
        "trigger_met": True,
        "trigger_reason": "early_blight detected (confidence 0.92) with 7-day rainfall 15.0mm exceeding threshold 10.0mm.",
    }), patch.object(AdvisoryAgent, "generate_advice", new_callable=AsyncMock, return_value={
        "advice": "Prune affected lower leaves immediately and apply copper fungicide.",
        "plain_language_treatment": "Prune affected lower leaves immediately and apply copper fungicide.",
    }), patch.object(ClaimsAgent, "draft_claim", new_callable=AsyncMock, return_value={
        "claim_id": "test-claim-001",
        "status": "draft_pending_confirmation",
        "drafted_at": "2026-06-29T12:00:00+00:00",
        "disease": "early_blight",
        "confidence": 0.92,
        "trigger_reason": "early_blight detected (confidence 0.92) with 7-day rainfall 15.0mm exceeding threshold 10.0mm.",
        "location": {"latitude": -1.2921, "longitude": 36.8219},
        "farmer_id": "FARMER-001",
        "requires_farmer_confirmation": True,
        "claim_narrative": "A diagnostic assessment indicated early blight with 92% confidence.",
    }):
        orchestrator = Orchestrator()
        result = await orchestrator.execute_workflow(
            image_bytes=b"fake_image",
            content_type="image/jpeg",
            latitude=-1.2921,
            longitude=36.8219,
            farmer_id="FARMER-001",
        )

    print("Full compiled response:")
    print(json.dumps(result, indent=2))

    assert result["insurance_claim"] is not None
    assert result["insurance_claim"]["status"] == "draft_pending_confirmation"
    assert result["environmental_report"] is not None
    assert result["environmental_report"]["trigger_met"] is True
    assert result["disease_report"]["disease"] == "early_blight"


@pytest.mark.asyncio
async def test_diseased_trigger_not_met():
    """Scenario (b): diseased + trigger_met=False → no claim."""
    print("\n\n--- Scenario (b): Diseased + trigger_met=False ---")

    with patch.object(VisionAgent, "analyze_image", new_callable=AsyncMock, return_value={
        "disease": "late_blight",
        "confidence": 0.90,
        "visual_evidence": "Water-soaked lesions on leaf margins.",
    }), patch.object(ConditionsAgent, "fetch_environmental_risk", new_callable=AsyncMock, return_value={
        "weather_summary": "Current: 30°C, 40% RH. 7-day forecast rainfall: 3.5mm.",
        "soil_summary": "7-day avg root-zone wetness: 0.3, profile moisture: 0.2, RH: 45%.",
        "trigger_met": False,
        "trigger_reason": "7-day rainfall 3.5mm does not exceed threshold 10.0mm for late_blight.",
    }), patch.object(AdvisoryAgent, "generate_advice", new_callable=AsyncMock, return_value={
        "advice": "Monitor for further spread. Apply copper fungicide preventively.",
        "plain_language_treatment": "Monitor for further spread. Apply copper fungicide preventively.",
    }):
        orchestrator = Orchestrator()
        result = await orchestrator.execute_workflow(
            image_bytes=b"fake_image",
            content_type="image/jpeg",
            latitude=0.5123,
            longitude=34.1234,
            farmer_id="FARMER-002",
        )

    print("Full compiled response:")
    print(json.dumps(result, indent=2))

    assert result["insurance_claim"] is None
    assert result["environmental_report"] is not None
    assert result["environmental_report"]["trigger_met"] is False
    assert result["disease_report"]["disease"] == "late_blight"


@pytest.mark.asyncio
async def test_healthy_skips_conditions_and_claims():
    """Scenario (c): healthy → Conditions/Claims both skipped."""
    print("\n\n--- Scenario (c): Healthy -> skip Conditions/Claims ---")

    mock_conditions = AsyncMock()
    mock_claims = AsyncMock()

    with patch.object(VisionAgent, "analyze_image", new_callable=AsyncMock, return_value={
        "disease": "healthy",
        "confidence": 0.95,
        "visual_evidence": "Uniform green foliage, no necrosis or spots.",
    }), patch.object(ConditionsAgent, "fetch_environmental_risk", mock_conditions), \
         patch.object(AdvisoryAgent, "generate_advice", new_callable=AsyncMock, return_value={
        "advice": "Your tomato plant looks perfectly healthy.",
        "plain_language_treatment": "Your tomato plant looks perfectly healthy.",
    }), patch.object(ClaimsAgent, "draft_claim", mock_claims):
        orchestrator = Orchestrator()
        result = await orchestrator.execute_workflow(
            image_bytes=b"fake_image",
            content_type="image/jpeg",
            latitude=-1.2921,
            longitude=36.8219,
            farmer_id="FARMER-003",
        )

    print("Full compiled response:")
    print(json.dumps(result, indent=2))

    assert result["insurance_claim"] is None
    assert result["environmental_report"] is None
    assert result["disease_report"]["disease"] == "healthy"
    mock_conditions.assert_not_called()
    mock_claims.assert_not_called()
