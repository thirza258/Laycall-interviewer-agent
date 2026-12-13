"""Decide whether the next interview turn should probe missing evidence."""
from __future__ import annotations

import json

from app.agents.utils import parse_and_validate_llm_json
from app.ai.prompts.defaults import ADAPTIVE_FOLLOW_UP_PROMPT
from app.llm.client import OpenRouterClient
from app.llm.models import LLMRequest
from app.schemas.intelligence import FollowUpDecision


class AdaptiveInterviewerAgent:
    def __init__(self, llm_client: OpenRouterClient):
        self.llm_client = llm_client

    async def decide(
        self,
        *,
        job_context: str,
        question: str,
        answer: str,
        competencies: list[str],
        remaining_budget: int,
        current_difficulty: str | None = None,
        recent_scores: list[int] | None = None,
    ) -> FollowUpDecision:
        response = await self.llm_client.generate_completion(LLMRequest(
            messages=[
                {"role": "system", "content": ADAPTIVE_FOLLOW_UP_PROMPT.system_instructions},
                {"role": "user", "content": json.dumps({
                    "job_context": job_context[:2500],
                    "question": question,
                    "answer": answer,
                    "competencies": competencies,
                    "remaining_budget": remaining_budget,
                    "current_difficulty": current_difficulty,
                    "recent_scores": recent_scores or [],
                })},
            ],
            temperature=0.2,
            max_tokens=500,
            response_format={"type": "json_object"},
            task="adaptive_follow_up",
            prompt_id=ADAPTIVE_FOLLOW_UP_PROMPT.prompt_id,
            prompt_version=ADAPTIVE_FOLLOW_UP_PROMPT.version,
        ))
        decision = parse_and_validate_llm_json(response.content, FollowUpDecision)
        if decision.ask_follow_up and not (decision.question or "").strip():
            # A malformed decision must not create an empty question.
            decision.ask_follow_up = False
            decision.rationale = decision.rationale or "Model requested a follow-up without a question."
        return decision