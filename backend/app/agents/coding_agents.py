"""Coding challenge generation and solution evaluation."""
from __future__ import annotations

import json

from app.agents.utils import parse_and_validate_llm_json
from app.ai.prompts.defaults import CODING_EVALUATION_PROMPT
from app.llm.client import OpenRouterClient
from app.llm.models import LLMRequest
from app.schemas.coding import CodingChallenge, CodingEvaluation

CHALLENGE_PROMPT = """You create one coding interview challenge for the requested role,
seniority, difficulty and language. The challenge must be solvable in 20-35 minutes and
must have deterministic stdin/stdout test cases (program reads stdin, writes stdout).
Return ONLY JSON:
{"title": "...", "problem_statement": "complete statement", "constraints": ["..."],
 "examples": ["Input: ...\\nOutput: ..."], "starter_code": "code skeleton",
 "test_cases": [{"name": "sample 1", "input": "...", "expected_output": "...", "hidden": false},
                {"name": "hidden 1", "input": "...", "expected_output": "...", "hidden": true}]}
Include 2-3 visible sample tests and 3-5 hidden tests covering edge cases. Expected output
must match exactly what a correct program prints. Do not include explanations outside JSON."""


class CodingChallengeAgent:
    def __init__(self, llm_client: OpenRouterClient):
        self.llm_client = llm_client

    async def generate(self, *, language: str, role: str, difficulty: str) -> CodingChallenge:
        response = await self.llm_client.generate_completion(LLMRequest(
            messages=[
                {"role": "system", "content": CHALLENGE_PROMPT},
                {"role": "user", "content": json.dumps({
                    "language": language, "role": role, "difficulty": difficulty,
                })},
            ],
            temperature=0.6,
            max_tokens=3000,
            response_format={"type": "json_object"},
            task="question_generation",
            prompt_id="coding_challenge",
            prompt_version=1,
        ))
        return parse_and_validate_llm_json(response.content, CodingChallenge)


class CodingEvaluationAgent:
    def __init__(self, llm_client: OpenRouterClient):
        self.llm_client = llm_client

    async def evaluate(self, *, challenge: dict, language: str, code: str,
                       test_results: list[dict], explanation: str | None) -> CodingEvaluation:
        response = await self.llm_client.generate_completion(LLMRequest(
            messages=[
                {"role": "system", "content": CODING_EVALUATION_PROMPT.system_instructions},
                {"role": "user", "content": json.dumps({
                    "challenge": challenge,
                    "language": language,
                    "code": code[:20000],
                    "test_results": test_results,
                    "explanation": explanation,
                })},
            ],
            temperature=0.1,
            max_tokens=1500,
            response_format={"type": "json_object"},
            task="coding_evaluation",
            prompt_id=CODING_EVALUATION_PROMPT.prompt_id,
            prompt_version=CODING_EVALUATION_PROMPT.version,
        ))
        return parse_and_validate_llm_json(response.content, CodingEvaluation)