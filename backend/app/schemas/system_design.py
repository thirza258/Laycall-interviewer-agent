from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

NodeType = Literal[
    "client", "api_gateway", "load_balancer", "service", "database", "cache",
    "queue", "object_storage", "external_service", "cdn", "monitoring",
]


class DiagramNode(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    type: NodeType
    label: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    x: float = 0
    y: float = 0


class DiagramEdge(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    source: str = Field(min_length=1, max_length=64)
    target: str = Field(min_length=1, max_length=64)
    label: str | None = Field(default=None, max_length=120)


class Diagram(BaseModel):
    nodes: list[DiagramNode] = Field(default_factory=list, max_length=100)
    edges: list[DiagramEdge] = Field(default_factory=list, max_length=200)


class SystemDesignSessionCreate(BaseModel):
    problem: str = Field(min_length=10, max_length=4000)
    role: str | None = Field(default=None, max_length=200)
    interview_id: int | None = None


class SystemDesignUpdate(BaseModel):
    diagram: Diagram | None = None
    notes: str | None = Field(default=None, max_length=10000)


class SystemDesignAnalysis(BaseModel):
    assumptions: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    missing_components: list[str] = Field(default_factory=list)
    bottlenecks: list[str] = Field(default_factory=list)
    failure_scenarios: list[str] = Field(default_factory=list)
    alternatives: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    score: int = Field(ge=0, le=100)


class SystemDesignSessionResponse(BaseModel):
    id: str
    problem: str
    role: str | None = None
    status: str
    diagram: dict
    notes: str | None = None
    analysis: dict | None = None
    created_at: datetime
    updated_at: datetime