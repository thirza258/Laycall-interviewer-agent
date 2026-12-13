"""System design analysis and progressive probing questions."""
from __future__ import annotations

import json

from pydantic import BaseModel, Field

from app.agents.utils import parse_and_validate_llm_json
from app.ai.prompts.defaults import SYSTEM_DESIGN_ANALYSIS_PROMPT
from app.llm.client import OpenRouterClient
from app.llm.models import LLMRequest
from app.schemas.system_design import SystemDesignAnalysis


class DesignQuestion(BaseModel):
    question: str = Field(min_length=10, max_length=1000)
    rationale: str | None = Field(default=None, max_length=1000)


class SystemDesignAgent:
    def __init__(self, llm_client: OpenRouterClient):
        self.llm_client = llm_client

    async def analyze(self, *, problem: str, diagram: dict, notes: str | None) -> SystemDesignAnalysis:
        response = await self.llm_client.generate_completion(LLMRequest(
            messages=[
                {"role": "system", "content": SYSTEM_DESIGN_ANALYSIS_PROMPT.system_instructions},
                {"role": "user", "content": json.dumps({
                    "problem": problem,
                    "diagram": diagram,
                    "notes": notes,
                })},
            ],
            temperature=0.2,
            max_tokens=3000,
            response_format={"type": "json_object"},
            task="system_design_analysis",
            prompt_id=SYSTEM_DESIGN_ANALYSIS_PROMPT.prompt_id,
            prompt_version=SYSTEM_DESIGN_ANALYSIS_PROMPT.version,
        ))
        return parse_and_validate_llm_json(response.content, SystemDesignAnalysis)

    async def next_question(self, *, problem: str, diagram: dict, notes: str | None,
                            previous: list[str]) -> DesignQuestion:
        response = await self.llm_client.generate_completion(LLMRequest(
            messages=[
                {"role": "system", "content": (
                    "You are a senior system design interviewer. Ask ONE next question that "
                    "progressively probes the design, based on what is currently on the board. "
                    "Prefer load estimates, data model, consistency, caching, failure handling, "
                    "security and scaling. Do not repeat a previous question. Return JSON "
                    '{"question": "...", "rationale": "..."}.'
                )},
                {"role": "user", "content": json.dumps({
                    "problem": problem, "diagram": diagram, "notes": notes,
                    "already_asked": previous[-20:],
                })},
            ],
            temperature=0.4,
            max_tokens=500,
            response_format={"type": "json_object"},
            task="system_design_analysis",
            prompt_id=SYSTEM_DESIGN_ANALYSIS_PROMPT.prompt_id,
            prompt_version=SYSTEM_DESIGN_ANALYSIS_PROMPT.version,
        ))
        return parse_and_validate_llm_json(response.content, DesignQuestion)