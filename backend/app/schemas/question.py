from pydantic import BaseModel, Field, ConfigDict

class QuestionResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={
            "example": {
                "question_id": 1,
                "question": "Tell me about a time you optimized a slow database query."
            }
        }
    )

    question_id: int = Field(..., alias="question_id")
    question: str = Field(...)
    difficulty: str | None = None
    competency: str | None = None
    is_follow_up: bool = False
    rationale: str | None = None