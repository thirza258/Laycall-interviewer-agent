from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class CoachingPlan(Base):
    __tablename__ = "coaching_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True, nullable=False)
    source_interview_id: Mapped[int | None] = mapped_column(
        ForeignKey("interviews.id", ondelete="SET NULL"), index=True
    )
    target_role: Mapped[str | None] = mapped_column(String(200))
    summary: Mapped[str | None] = mapped_column(Text)
    focus_competencies: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    verified_capabilities: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    ai_suggestions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    items: Mapped[list["CoachingPlanItem"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan", order_by="CoachingPlanItem.sequence"
    )


class CoachingPlanItem(Base):
    __tablename__ = "coaching_plan_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    plan_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("coaching_plans.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    competency: Mapped[str] = mapped_column(String(120), nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    current_level: Mapped[str | None] = mapped_column(String(40))
    target_level: Mapped[str | None] = mapped_column(String(40))
    activities: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    exercises: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    estimated_effort: Mapped[str | None] = mapped_column(String(80))
    completion_criteria: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    plan: Mapped["CoachingPlan"] = relationship(back_populates="items")


class CoachingProgress(Base):
    __tablename__ = "coaching_progress"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    plan_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("coaching_plans.id", ondelete="CASCADE"), index=True, nullable=False
    )
    item_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("coaching_plan_items.id", ondelete="SET NULL"), index=True
    )
    note: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[str | None] = mapped_column(Text)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())