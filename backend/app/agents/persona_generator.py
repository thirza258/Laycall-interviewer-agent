"""Generate consistent fictional candidate personas for HR practice."""
import json

from app.agents.utils import parse_and_validate_llm_json
from app.llm.client import OpenRouterClient
from app.llm.models import LLMRequest
from app.schemas.hr_interview import CandidateProfile, HrPersonaRequest

PERSONA_PROMPT = """Create one fictional job candidate for an interviewer-training simulation.
Return ONLY a JSON object with these fields:
{"name": "invented name", "role": "target role", "level": "junior|mid|senior",
 "skills": ["3-8 concrete skills"], "background": "one-paragraph career summary",
 "experience": ["2-5 employment history entries with company, title and dates"],
 "projects": ["2-4 project descriptions with outcome and the candidate's contribution"],
 "communication_style": "how this person speaks (concise, rambling, precise, nervous...)",
 "interview_behavior": "how they handle pressure, ambiguity, unknowns and follow-ups",
 "strengths": ["2-4 professional strengths"], "weaknesses": ["2-4 believable weaknesses"]}
The profile must be internally consistent: skills, experience, projects and level agree.
Include imperfect knowledge and at least one realistic weakness. Avoid stereotypes and any
claims about protected characteristics, accent, appearance or personality diagnostics.
The candidate must be clearly fictional and must not reference a real person."""


class PersonaGeneratorAgent:
    def __init__(self, llm_client: OpenRouterClient):
        self.llm_client = llm_client

    async def generate(self, request: HrPersonaRequest) -> CandidateProfile:
        response = await self.llm_client.generate_completion(LLMRequest(
            messages=[
                {"role": "system", "content": PERSONA_PROMPT},
                {"role": "user", "content": json.dumps({
                    "role": request.role,
                    "level": request.level,
                    "scenario_type": request.scenario_type,
                    "desired_skills": request.skills,
                    "traits_to_include": request.traits,
                })},
            ],
            temperature=0.8,
            max_tokens=1200,
            response_format={"type": "json_object"},
        ))
        return parse_and_validate_llm_json(response.content, CandidateProfile)