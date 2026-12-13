"""LLM scoring for free-text assessment responses."""
from __future__ import annotations

import json

from pydantic import BaseModel, Field

from app.agents.utils import parse_and_validate_llm_json
from app.ai.prompts.defaults import ASSESSMENT_EVALUATION_PROMPT
from app.llm.client import OpenRouterClient
from app.llm.models import LLMRequest


class QuestionScore(BaseModel):
    question_id: int
    score: float = Field(ge=0, le=10)
    feedback: str = Field(min_length=1, max_length=1000)
    evidence: list[str] = Field(default_factory=list)


class AssessmentEvaluationDraft(BaseModel):
    question_scores: list[QuestionScore] = Field(min_length=1)
    weak_areas: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)


class AssessmentEvaluationAgent:
    def __init__(self, llm_client: OpenRouterClient):
        self.llm_client = llm_client

    async def evaluate(self, *, role: str, seniority: str, items: list[dict]) -> AssessmentEvaluationDraft:
        response = await self.llm_client.generate_completion(LLMRequest(
            messages=[
                {"role": "system", "content": ASSESSMENT_EVALUATION_PROMPT.system_instructions},
                {"role": "user", "content": json.dumps({
                    "role": role, "seniority": seniority, "questions_and_answers": items,
                })},
            ],
            temperature=0.1,
            max_tokens=2500,
            response_format={"type": "json_object"},
            task="assessment_evaluation",
            prompt_id=ASSESSMENT_EVALUATION_PROMPT.prompt_id,
            prompt_version=ASSESSMENT_EVALUATION_PROMPT.version,
        ))
        return parse_and_validate_llm_json(response.content, AssessmentEvaluationDraft)