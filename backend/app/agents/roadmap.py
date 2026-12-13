"""Career roadmap generation and revision."""
from __future__ import annotations

import json

from pydantic import BaseModel, Field

from app.agents.utils import parse_and_validate_llm_json
from app.ai.prompts.defaults import ROADMAP_PROMPT
from app.llm.client import OpenRouterClient
from app.llm.models import LLMRequest


class RoadmapMilestoneDraft(BaseModel):
    title: str = Field(max_length=200)
    description: str | None = None
    skills: list[str] = Field(default_factory=list)
    projects: list[str] = Field(default_factory=list)
    interview_prep: list[str] = Field(default_factory=list)
    assessment_checkpoint: dict = Field(default_factory=dict)


class RoadmapDraft(BaseModel):
    summary: str | None = None
    skill_profile: dict = Field(default_factory=dict)
    gaps: list[str] = Field(default_factory=list)
    milestones: list[RoadmapMilestoneDraft] = Field(min_length=1, max_length=8)


class RoadmapAgent:
    def __init__(self, llm_client: OpenRouterClient):
        self.llm_client = llm_client

    async def generate(self, *, current_role: str, target_role: str, seniority: str | None,
                       industry: str | None, timeline_months: int | None, evidence: dict) -> RoadmapDraft:
        response = await self.llm_client.generate_completion(LLMRequest(
            messages=[
                {"role": "system", "content": ROADMAP_PROMPT.system_instructions},
                {"role": "user", "content": json.dumps({
                    "current_role": current_role,
                    "target_role": target_role,
                    "seniority": seniority,
                    "industry": industry,
                    "timeline_months": timeline_months,
                    "evidence": evidence,
                })},
            ],
            temperature=0.3,
            max_tokens=3000,
            response_format={"type": "json_object"},
            task="roadmap_generation",
            prompt_id=ROADMAP_PROMPT.prompt_id,
            prompt_version=ROADMAP_PROMPT.version,
        ))
        return parse_and_validate_llm_json(response.content, RoadmapDraft)