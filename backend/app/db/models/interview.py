from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class InterviewStatus(str, Enum):
    """Stored lifecycle values.

    `pending` is kept as the persisted spelling for the PREPARING stage so
    existing clients and rows keep working; `draft`, `cancelled`, `failed`,
    `expired` and `evaluated` complete the state machine.
    """

    DRAFT = "draft"
    PREPARING = "pending"
    # Backwards-compatible alias for code and rows written before the
    # lifecycle vocabulary was expanded.
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    EVALUATED = "evaluated"
    CANCELLED = "cancelled"
    FAILED = "failed"
    EXPIRED = "expired"
    ARCHIVED = "archived"


class InterviewType(str, Enum):
    CANDIDATE = "candidate"
    HR = "hr"
    CODING = "coding"
    SYSTEM_DESIGN = "system_design"


# Allowed transitions. Legacy rows may hold any of the status strings; the
# service validates transitions rather than trusting callers to set status.
INTERVIEW_TRANSITIONS: dict[str, set[str]] = {
    InterviewStatus.DRAFT.value: {
        InterviewStatus.PREPARING.value, InterviewStatus.CANCELLED.value
    },
    InterviewStatus.PREPARING.value: {
        InterviewStatus.IN_PROGRESS.value,
        InterviewStatus.FAILED.value,
        InterviewStatus.CANCELLED.value,
        InterviewStatus.EXPIRED.value,
    },
    InterviewStatus.IN_PROGRESS.value: {
        InterviewStatus.COMPLETED.value,
        InterviewStatus.CANCELLED.value,
        InterviewStatus.FAILED.value,
        InterviewStatus.EXPIRED.value,
    },
    InterviewStatus.COMPLETED.value: {
        InterviewStatus.EVALUATED.value, InterviewStatus.ARCHIVED.value
    },
    InterviewStatus.EVALUATED.value: {InterviewStatus.ARCHIVED.value},
    InterviewStatus.FAILED.value: {InterviewStatus.PREPARING.value, InterviewStatus.CANCELLED.value},
    InterviewStatus.CANCELLED.value: {InterviewStatus.ARCHIVED.value},
    InterviewStatus.EXPIRED.value: {InterviewStatus.ARCHIVED.value},
    InterviewStatus.ARCHIVED.value: set(),
}


class Interview(Base):
    __tablename__ = "interviews"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(50), default=InterviewStatus.PREPARING.value, index=True)
    interview_type: Mapped[str] = mapped_column(
        String(30), default=InterviewType.CANDIDATE.value, index=True, nullable=False
    )

    # Interview configuration (Phase 3/4)
    title: Mapped[str | None] = mapped_column(String(200))
    company: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[str | None] = mapped_column(String(200))
    experience_level: Mapped[str | None] = mapped_column(String(40))
    difficulty: Mapped[str | None] = mapped_column(String(20))
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    duration_minutes: Mapped[int | None] = mapped_column(Integer)
    target_competencies: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    # Lifecycle metadata
    evaluation_status: Mapped[str] = mapped_column(String(30), default="not_started", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships (cascade delete ensures child records are removed if interview is deleted)
    resumes: Mapped[list["Resume"]] = relationship(back_populates="interview", cascade="all, delete-orphan")
    job_descriptions: Mapped[list["JobDescription"]] = relationship(
        back_populates="interview", cascade="all, delete-orphan"
    )
    interview_specs: Mapped[list["InterviewSpec"]] = relationship(
        back_populates="interview", cascade="all, delete-orphan"
    )
    questions: Mapped[list["Question"]] = relationship(back_populates="interview", cascade="all, delete-orphan")
    reports: Mapped[list["InterviewReport"]] = relationship(
        back_populates="interview", cascade="all, delete-orphan"
    )
    competency_evaluations: Mapped[list["CompetencyEvaluation"]] = relationship(
        back_populates="interview", cascade="all, delete-orphan"
    )

    def is_completed(self) -> bool:
        return self.status in {
            InterviewStatus.COMPLETED.value,
            InterviewStatus.EVALUATED.value,
        }

    def mark_completed(self) -> None:
        self.status = InterviewStatus.COMPLETED.value
        self.completed_at = self.completed_at or datetime.now(timezone.utc)