"""
AgroSentinel - Advisory Agent

This agent synthesizes plant pathology diagnosis with current weather and soil 
data to draft plain-language agricultural recommendations for smallholder farmers.

System instructions are loaded from agents/prompts/advisory_agent.md.
"""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class AdvisoryAgent:
    """
    Agent responsible for translating scientific diagnosis and weather parameters 
    into actionable, farmer-friendly guidance.
    """

    def __init__(self):
        self.prompt_path = Path(__file__).parent / "prompts" / "advisory_agent.md"
        self.system_instruction = self._load_prompt()
        logger.info("Advisory Agent initialized.")

    def _load_prompt(self) -> str:
        """
        Loads the system prompt from the corresponding markdown file.
        """
        if not self.prompt_path.exists():
            logger.error(f"Prompt file not found at {self.prompt_path}")
            return "You are an agricultural extension officer providing practical advice to farmers."
        
        with open(self.prompt_path, "r", encoding="utf-8") as f:
            return f.read()

    async def generate_advice(self, diagnosis_report: dict, conditions_report: dict) -> dict:
        """
        Synthesizes advisory content.

        Args:
            diagnosis_report (dict): Output from the Vision Agent.
            conditions_report (dict): Output from the Conditions Agent.

        Returns:
            dict: Structured result matching prompt output expectations:
                  - explanation (str)
                  - immediate_actions (list[str])
                  - environmental_warnings (str)
                  - treatment_options (dict)
                  - prevention_steps (list[str])
        """
        diagnosis = diagnosis_report.get("diagnosis", "Unknown")
        risk_score = conditions_report.get("risk_score", 0.0)

        logger.info(f"Synthesizing advisory for disease: {diagnosis} with env risk: {risk_score}")

        # In concrete implementation, construct prompt context and invoke Gemini LLM API
        return {
            "explanation": f"Your tomato plant is showing symptoms of {diagnosis}.",
            "immediate_actions": [
                "Carefully prune infected lower leaves and burn or bury them away from the field.",
                "Avoid working in the field when plants are wet to prevent spreading spores."
            ],
            "environmental_warnings": "The current high relative humidity makes it easier for spores to spread. Avoid overhead watering.",
            "treatment_options": {
                "organic": "Apply copper-based sprays or bio-fungicides like Bacillus subtilis.",
                "chemical": "If infection spreads rapidly, consider preventive chlorothalonil or mancozeb applications."
            },
            "prevention_steps": [
                "Practice crop rotation (do not plant tomatoes or potatoes in the same soil next season).",
                "Ensure proper plant spacing for good ventilation."
            ]
        }
