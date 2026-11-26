import json
import logging
from typing import Optional, Dict, Any
import httpx
from app.config import settings

logger = logging.getLogger(__name__)

class LLMClient:
    def __init__(
        self,
        base_url: str = settings.OLLAMA_BASE_URL,
        model: str = settings.OLLAMA_MODEL,
        timeout: float = settings.LLM_TIMEOUT_SECONDS,
        temperature: float = settings.LLM_TEMPERATURE
    ):
        self.base_url = base_url
        self.model = model
        self.timeout = timeout
        self.temperature = temperature

    async def check_availability(self) -> bool:
        """Checks if local Ollama daemon is reachable and responding."""
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                res = await client.get(f"{self.base_url}/api/tags")
                return res.status_code == 200
        except Exception:
            return False

    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        json_format: bool = False
    ) -> str:
        """Sends a generation request to the local Ollama instance with optional JSON format enforcement."""
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": self.temperature
            }
        }
        if system_prompt:
            payload["system"] = system_prompt
        if json_format:
            payload["format"] = "json"

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(f"{self.base_url}/api/generate", json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    return data.get("response", "").strip()
                else:
                    logger.warning(f"Ollama returned HTTP {resp.status_code}: {resp.text}")
        except Exception as e:
            logger.warning(f"Ollama connection error: {e}. Checking fallback.")

        # Fallback handling for offline / starting daemon
        if settings.MOCK_LLM_FALLBACK:
            return self._generate_fallback(prompt, json_format)
        
        raise RuntimeError(f"Ollama at {self.base_url} is unreachable and fallback is disabled.")

    def _generate_fallback(self, prompt: str, json_format: bool) -> str:
        """Lightweight deterministic fallback generator when Ollama is offline."""
        prompt_lower = prompt.lower()

        # Email Generation fallback
        if "outreach" in prompt_lower or "draft a" in prompt_lower or ("subject" in prompt_lower and "body" in prompt_lower):
            data = {
                "subject": "Reducing facility operating overhead",
                "body": (
                    "Hello,\n\n"
                    "I noticed your active manufacturing operations and focus on production efficiency. "
                    "Many plant directors we work with often face unmonitored utility fluctuations that inflate operational margins by 15-20%.\n\n"
                    "We built an automated energy telemetry solution designed to track and mitigate peak load consumption without downtime. "
                    "Would you be open to a brief 10-minute introductory conversation next Tuesday to see if this makes sense for your facilities?\n\n"
                    "Best regards,\nProspectAI Team\n\nP.S. Reply stop to opt out."
                )
            }
            return json.dumps(data) if json_format else str(data)

        # Qualification fallback
        if "qualification" in prompt_lower or "scoring rubric" in prompt_lower or "100-point" in prompt_lower:
            data = {
                "qualification_score": 82.5,
                "qualification_category": "high_priority",
                "scoring_breakdown": {
                    "industry_relevance": 22.0,
                    "product_requirement": 21.0,
                    "company_suitability": 17.5,
                    "contact_relevance": 11.0,
                    "available_information": 11.0
                },
                "total_score": 82.5,
                "category": "high_priority",
                "explanation": "Company strongly aligns with target manufacturing sector; operations require automated efficiency and energy monitoring."
            }
            return json.dumps(data) if json_format else str(data)

        # Company Research fallback
        if "research report" in prompt_lower or "business_summary" in prompt_lower or "research analyst" in prompt_lower:
            data = {
                "business_summary": "Active enterprise manufacturing entity with domestic distribution and multi-unit production facilities.",
                "potential_requirements": "Modernization of legacy facility monitoring and workflow operational cost reductions.",
                "identified_pain_points": [
                    "High unmetered utility costs across distributed manufacturing plants",
                    "Manual logging creating delays in predictive maintenance"
                ],
                "fit_rationale": "High operating overhead makes automated energy telemetry immediately ROI-positive."
            }
            return json.dumps(data) if json_format else str(data)

        # Reply Classification fallback
        if "classify" in prompt_lower or "incoming email" in prompt_lower or "available classifications" in prompt_lower:
            data = {
                "classification": "interested",
                "confidence": "high",
                "reasoning": "The response expresses willingness to discuss and requests available meeting times.",
                "suggested_draft": "Thanks for your response! Would Thursday at 2:00 PM EST work for a quick call?"
            }
            return json.dumps(data) if json_format else str(data)

        default_data = {
            "status": "processed",
            "message": "Fallback response generated while Ollama is offline."
        }
        return json.dumps(default_data) if json_format else "Fallback response generated."

llm_client = LLMClient()
