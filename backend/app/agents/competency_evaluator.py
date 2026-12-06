"""Evidence-grounded competency evaluation."""
from __future__ import annotations

import json

from app.agents.utils import parse_and_validate_llm_json
from app.ai.prompts.defaults import COMPETENCY_EVALUATION_PROMPT
from app.llm.client import OpenRouterClient
from app.llm.models import LLMRequest
from app.schemas.intelligence import CompetencyAssessment

RUBRIC = """1 - No demonstrated understanding
2 - Basic understanding with significant gaps
3 - Competent but incomplete
4 - Strong understanding and practical application
5 - Excellent depth, reasoning and trade-off awareness"""


class CompetencyEvaluationAgent:
    def __init__(self, llm_client: OpenRouterClient):
        self.llm_client = llm_client

    async def evaluate(self, *, competency: str, question: str, answer: str,
                       job_context: str | None = None) -> CompetencyAssessment:
        response = await self.llm_client.generate_completion(LLMRequest(
            messages=[
                {"role": "system", "content": COMPETENCY_EVALUATION_PROMPT.system_instructions},
                {"role": "user", "content": json.dumps({
                    "competency": competency,
                    "rubric": RUBRIC,
                    "question": question,
                    "answer": answer,
                    "job_context": (job_context or "")[:2000],
                })},
            ],
            temperature=0.1,
            max_tokens=900,
            response_format={"type": "json_object"},
            task="competency_evaluation",
            prompt_id=COMPETENCY_EVALUATION_PROMPT.prompt_id,
            prompt_version=COMPETENCY_EVALUATION_PROMPT.version,
        ))
        result = parse_and_validate_llm_json(response.content, CompetencyAssessment)
        if not result.evidence:
            # No citations means the model did not ground its score. Keep the
            # record but mark confidence honestly low.
            result.confidence = min(result.confidence, 0.35)
        return result