from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Language = Literal["python", "javascript", "typescript", "java", "cpp", "go"]


class TestCase(BaseModel):
    name: str = Field(default="case", max_length=120)
    input: str = Field(default="", max_length=20000)
    expected_output: str = Field(default="", max_length=20000)
    hidden: bool = False


class CodingChallenge(BaseModel):
    title: str = Field(max_length=200)
    problem_statement: str = Field(min_length=20, max_length=8000)
    constraints: list[str] = Field(default_factory=list, max_length=12)
    examples: list[str] = Field(default_factory=list, max_length=6)
    starter_code: str = Field(default="", max_length=8000)
    test_cases: list[TestCase] = Field(min_length=1, max_length=20)


class CodingSessionCreate(BaseModel):
    language: Language
    role: str = Field(min_length=2, max_length=200)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    interview_id: int | None = None


class CodingExecuteRequest(BaseModel):
    code: str = Field(min_length=1, max_length=65536)
    custom_input: str | None = Field(default=None, max_length=20000)


class CodingSubmitRequest(CodingExecuteRequest):
    explanation: str | None = Field(default=None, max_length=4000)


class CodingSessionResponse(BaseModel):
    id: str
    language: str
    role: str
    difficulty: str
    status: str
    title: str
    problem_statement: str
    constraints: list[str]
    examples: list[str]
    starter_code: str
    sample_tests: list[dict]
    code: str
    created_at: datetime


class TestResult(BaseModel):
    name: str
    passed: bool
    expected_output: str | None = None
    actual_output: str | None = None
    error: str | None = None
    runtime_ms: int | None = None


class CodingEvaluation(BaseModel):
    overall_score: int = Field(ge=0, le=100)
    correctness_score: int = Field(ge=0, le=10)
    edge_cases_score: int = Field(ge=0, le=10)
    complexity_score: int = Field(ge=0, le=10)
    readability_score: int = Field(ge=0, le=10)
    maintainability_score: int = Field(ge=0, le=10)
    algorithm_score: int = Field(ge=0, le=10)
    explanation_score: int = Field(default=0, ge=0, le=10)
    verdict: str = Field(max_length=200)
    time_complexity: str | None = None
    space_complexity: str | None = None
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)