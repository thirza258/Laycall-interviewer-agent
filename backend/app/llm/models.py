from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class LLMRequest(BaseModel):
    messages: List[Dict[str, str]] = Field(
        ...,
        min_length=1,
        description="List of chat messages (e.g., [{'role': 'user', 'content': '...'}])",
    )
    model: Optional[str] = Field(
        default=None,
        description="Model identifier. Defaults to task routing.",
    )
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(default=None, ge=1)
    response_format: Optional[Dict[str, str]] = Field(
        default=None, description="e.g., {'type': 'json_object'}"
    )
    task: Optional[str] = Field(default=None, description="Routing task, e.g. answer_evaluation")
    prompt_id: Optional[str] = None
    prompt_version: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class LLMUsage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class LLMResponse(BaseModel):
    content: str
    model: str
    finish_reason: str
    usage: Optional[LLMUsage] = None
    provider: Optional[str] = None
    trace_id: Optional[str] = None
    prompt_id: Optional[str] = None
    prompt_version: Optional[int] = None