import asyncio
import os
import pytest
import logging
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO)

from agents.advisory_agent import generate_advice, AdvisoryAgent

@pytest.mark.asyncio
async def test_generate_advice_early_blight():
    print("\n\n--- Test: Early Blight ---")
    disease = "early_blight"
    confidence = 0.95
    conditions = (
        "Current: 22.6°C, 50% RH, 0.0mm precip. 7-day forecast rainfall: 2.2mm. "
        "7-day avg root-zone wetness: 0.524, profile moisture: 0.522, RH: 68.228%."
    )
    advice = await generate_advice(disease, confidence, conditions)
    print(f"Advice:\n{advice}\n")
    assert advice

@pytest.mark.asyncio
async def test_generate_advice_healthy():
    print("\n\n--- Test: Healthy ---")
    disease = "healthy"
    confidence = 0.90
    conditions = ""
    advice = await generate_advice(disease, confidence, conditions)
    print(f"Advice:\n{advice}\n")
    assert advice

@pytest.mark.asyncio
async def test_generate_advice_unclear():
    print("\n\n--- Test: Unclear ---")
    disease = "unclear"
    confidence = 0.85
    conditions = ""
    advice = await generate_advice(disease, confidence, conditions)
    print(f"Advice:\n{advice}\n")
    assert advice

@pytest.mark.asyncio
async def test_advisory_agent_class_wrapper():
    print("\n\n--- Test: Class Wrapper ---")
    agent = AdvisoryAgent()
    diagnosis = {"disease": "early_blight", "confidence": 0.95}
    conditions = {"environmental_risk_score": 0.8}
    result = await agent.generate_advice(diagnosis, conditions)
    print(f"Class wrapper result:\n{result}\n")
    assert "advice" in result
    assert "plain_language_treatment" in result
