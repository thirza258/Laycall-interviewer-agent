"""Career coaching plan generation."""
from __future__ import annotations

import json

from pydantic import BaseModel, Field

from app.agents.utils import parse_and_validate_llm_json
from app.ai.prompts.defaults import CAREER_COACHING_PROMPT
from app.llm.client import OpenRouterClient
from app.llm.models import LLMRequest


class CoachingItemDraft(BaseModel):
    competency: str
    objective: str
    current_level: str | None = None
    target_level: str | None = None
    activities: list[str] = Field(default_factory=list)
    exercises: list[str] = Field(default_factory=list)
    estimated_effort: str | None = None
    completion_criteria: str | None = None


class CoachingPlanDraft(BaseModel):
    title: str
    summary: str | None = None
    focus_competencies: list[str] = Field(default_factory=list)
    items: list[CoachingItemDraft] = Field(min_length=1, max_length=8)


class CareerCoachAgent:
    def __init__(self, llm_client: OpenRouterClient):
        self.llm_client = llm_client

    async def create_plan(self, *, profile: dict, resume_text: str, evaluations: list[dict],
                          goals: str | None, history: list[dict],
                          target_role: str | None) -> CoachingPlanDraft:
        response = await self.llm_client.generate_completion(LLMRequest(
            messages=[
                {"role": "system", "content": CAREER_COACHING_PROMPT.system_instructions},
                {"role": "user", "content": json.dumps({
                    "profile": profile,
                    "resume_excerpt": (resume_text or "")[:4000],
                    "evaluations": evaluations[:20],
                    "goals": goals,
                    "history": history[:10],
                    "target_role": target_role,
                })},
            ],
            temperature=0.3,
            max_tokens=2500,
            response_format={"type": "json_object"},
            task="career_coaching",
            prompt_id=CAREER_COACHING_PROMPT.prompt_id,
            prompt_version=CAREER_COACHING_PROMPT.version,
        ))
        return parse_and_validate_llm_json(response.content, CoachingPlanDraft)