from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Evaluation(Base):
    __tablename__ = "evaluations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    answer_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("answers.id", ondelete="CASCADE"),
        index=True,
        unique=True,
    )
    technical_score: Mapped[int] = mapped_column(
        Integer,
        CheckConstraint(
            "technical_score >= 0 AND technical_score <= 10",
            name="ck_evaluations_technical_score_range",
        ),
        comment="Score 0-10 for technical accuracy",
    )
    communication_score: Mapped[int] = mapped_column(
        Integer,
        CheckConstraint(
            "communication_score >= 0 AND communication_score <= 10",
            name="ck_evaluations_communication_score_range",
        ),
        comment="Score 0-10 for communication clarity",
    )
    feedback: Mapped[str] = mapped_column(Text, comment="Constructive feedback for the candidate")
    confidence: Mapped[float | None] = mapped_column(Float)
    evidence: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    missing_evidence: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    recommendation: Mapped[str | None] = mapped_column(Text)
    prompt_id: Mapped[str | None] = mapped_column(String(80))
    prompt_version: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    answer: Mapped["Answer"] = relationship(back_populates="evaluation")