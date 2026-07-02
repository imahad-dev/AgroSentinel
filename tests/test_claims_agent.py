import asyncio
import pytest
import logging
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO)

from agents.claims_agent import draft_claim, ClaimsAgent

@pytest.mark.asyncio
async def test_claims_agent_early_blight():
    print("\n\n--- Test: Early Blight Claim ---")
    
    diagnosis_report = {
        "disease": "early_blight",
        "confidence": 0.92,
        "visual_evidence": "Dark brown circular lesions on leaves."
    }
    
    conditions_report = {
        "weather_summary": "Current: 24°C, 80% RH. 7-day forecast rainfall: 15.0mm.",
        "soil_summary": "7-day avg root-zone wetness: 0.8, profile moisture: 0.6, RH: 85%.",
        "trigger_met": True,
        "trigger_reason": "early_blight detected (confidence 0.92) with 7-day rainfall 15.0mm exceeding threshold 10.0mm."
    }
    
    farmer_id = "FARMER-8832"
    latitude = -1.2921
    longitude = 36.8219
    
    claim = await draft_claim(
        diagnosis_report=diagnosis_report,
        conditions_report=conditions_report,
        farmer_id=farmer_id,
        latitude=latitude,
        longitude=longitude
    )
    
    print("Claim Narrative:")
    print(claim["claim_narrative"])
    print("\nFull Claim object:")
    print(claim)
    
    # Deterministic assertions
    assert claim["status"] == "draft_pending_confirmation"
    assert claim["requires_farmer_confirmation"] is True
    assert claim["disease"] == "early_blight"
    assert claim["trigger_reason"] == conditions_report["trigger_reason"]
    assert claim["farmer_id"] == "FARMER-8832"

@pytest.mark.asyncio
async def test_claims_agent_tylcv():
    print("\n\n--- Test: TYLCV Claim ---")
    
    diagnosis_report = {
        "disease": "tylcv",
        "confidence": 0.88,
        "visual_evidence": "Severe upward leaf cupping and chlorotic margins."
    }
    
    conditions_report = {
        "weather_summary": "Current: 30°C, 40% RH. 7-day forecast rainfall: 0.0mm.",
        "soil_summary": "7-day avg root-zone wetness: 0.3, profile moisture: 0.2, RH: 45%.",
        "trigger_met": True,
        "trigger_reason": "TYLCV detected with high confidence (0.88); no rainfall condition required."
    }
    
    farmer_id = "FARMER-1123"
    latitude = 0.5123
    longitude = 34.1234
    
    # Testing the class wrapper to ensure keyword args are wired up correctly
    agent = ClaimsAgent()
    claim = await agent.draft_claim(
        farmer_id=farmer_id,
        latitude=latitude,
        longitude=longitude,
        diagnosis_report=diagnosis_report,
        conditions_report=conditions_report
    )
    
    print("Claim Narrative:")
    print(claim["claim_narrative"])
    print("\nFull Claim object:")
    print(claim)
    
    # Deterministic assertions
    assert claim["status"] == "draft_pending_confirmation"
    assert claim["requires_farmer_confirmation"] is True
    assert claim["disease"] == "tylcv"
    assert claim["trigger_reason"] == conditions_report["trigger_reason"]
