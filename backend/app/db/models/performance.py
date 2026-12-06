from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PerformanceMilestone(Base):
    __tablename__ = "performance_milestones"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    key: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    achieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_performance_milestones_user_key", "user_id", "key", unique=True),
    )


class InterviewerEvaluation(Base):
    """Structured feedback for someone practising as an interviewer (HR mode)."""

    __tablename__ = "interviewer_evaluations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="SET NULL"), index=True
    )
    hr_interview_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("hr_interviews.id", ondelete="SET NULL"), index=True
    )
    question_quality: Mapped[float | None] = mapped_column(Float)
    structure_score: Mapped[float | None] = mapped_column(Float)
    follow_up_score: Mapped[float | None] = mapped_column(Float)
    competency_coverage: Mapped[float | None] = mapped_column(Float)
    fairness_score: Mapped[float | None] = mapped_column(Float)
    feedback: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())