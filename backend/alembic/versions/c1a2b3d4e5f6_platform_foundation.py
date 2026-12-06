"""platform foundation: identity, ownership, AI infrastructure, career platform

Revision ID: c1a2b3d4e5f6
Revises: b7c89d1e6204
Create Date: 2026-12-05

This migration is additive. Legacy rows keep a NULL owner and remain invisible
to ordinary users; new rows are always stamped with the authenticated owner.
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "c1a2b3d4e5f6"
down_revision = "b7c89d1e6204"
branch_labels = None
depends_on = None


def _uuid_pk():
    return sa.Column("id", sa.String(36), primary_key=True)


def _timestamps():
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    # ------------------------------------------------------------------
    # Identity
    # ------------------------------------------------------------------
    op.create_table(
        "users",
        _uuid_pk(),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255)),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("email_verified_at", sa.DateTime(timezone=True)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_timestamps(),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "user_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("headline", sa.String(200)),
        sa.Column("location", sa.String(200)),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column("target_role", sa.String(200)),
        sa.Column("target_industry", sa.String(120)),
        sa.Column("current_role", sa.String(200)),
        sa.Column("seniority", sa.String(40)),
        sa.Column("career_goals", sa.Text()),
        sa.Column("skills", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("languages", sa.JSON(), nullable=False, server_default=sa.text("'[\"en\"]'")),
        sa.Column("notification_preferences", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("ai_preferences", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("onboarding_completed", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_timestamps(),
    )
    op.create_index("ix_user_profiles_user_id", "user_profiles", ["user_id"], unique=True)

    op.create_table(
        "user_sessions",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("family_id", sa.String(36), nullable=False),
        sa.Column("user_agent", sa.String(500)),
        sa.Column("ip_address", sa.String(64)),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index("ix_user_sessions_token_hash", "user_sessions", ["token_hash"], unique=True)
    op.create_index("ix_user_sessions_family_id", "user_sessions", ["family_id"])

    op.create_table(
        "oauth_accounts",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("provider_account_id", sa.String(255), nullable=False),
        sa.Column("email", sa.String(320)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("provider", "provider_account_id", name="uq_oauth_provider_account"),
    )
    op.create_index("ix_oauth_accounts_user_id", "oauth_accounts", ["user_id"])

    op.create_table(
        "one_time_tokens",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("purpose", sa.String(32), nullable=False),
        sa.Column("meta", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_one_time_tokens_user_id", "one_time_tokens", ["user_id"])
    op.create_index("ix_one_time_tokens_token_hash", "one_time_tokens", ["token_hash"], unique=True)
    op.create_index("ix_one_time_tokens_purpose", "one_time_tokens", ["purpose"])

    op.create_table(
        "audit_logs",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("resource_type", sa.String(80)),
        sa.Column("resource_id", sa.String(80)),
        sa.Column("ip_address", sa.String(64)),
        sa.Column("user_agent", sa.String(500)),
        sa.Column("meta", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_user_created", "audit_logs", ["user_id", "created_at"])

    op.create_table(
        "device_tokens",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token", sa.String(500), nullable=False, unique=True),
        sa.Column("platform", sa.String(20), nullable=False, server_default="android"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_device_tokens_user_id", "device_tokens", ["user_id"])

    # ------------------------------------------------------------------
    # Organizations (before HR interviews gain organization_id)
    # ------------------------------------------------------------------
    op.create_table(
        "organizations",
        _uuid_pk(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plan_slug", sa.String(40), nullable=False, server_default="team"),
        sa.Column("settings", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        *_timestamps(),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)
    op.create_index("ix_organizations_owner_id", "organizations", ["owner_id"])

    op.create_table(
        "organization_members",
        _uuid_pk(),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(30), nullable=False, server_default="member"),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_org_members_org_user"),
    )
    op.create_index("ix_org_members_organization_id", "organization_members", ["organization_id"])
    op.create_index("ix_org_members_user_id", "organization_members", ["user_id"])

    op.create_table(
        "organization_invitations",
        _uuid_pk(),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("role", sa.String(30), nullable=False, server_default="member"),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("invited_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_org_invitations_organization_id", "organization_invitations", ["organization_id"])
    op.create_index("ix_org_invitations_email", "organization_invitations", ["email"])
    op.create_index("ix_org_invitations_token_hash", "organization_invitations", ["token_hash"], unique=True)

    # ------------------------------------------------------------------
    # Existing tables: ownership and lifecycle columns
    # ------------------------------------------------------------------
    with op.batch_alter_table("interviews") as batch:
        batch.add_column(sa.Column("user_id", sa.String(36)))
        batch.add_column(sa.Column("interview_type", sa.String(30), nullable=False, server_default="candidate"))
        batch.add_column(sa.Column("title", sa.String(200)))
        batch.add_column(sa.Column("company", sa.String(200)))
        batch.add_column(sa.Column("role", sa.String(200)))
        batch.add_column(sa.Column("experience_level", sa.String(40)))
        batch.add_column(sa.Column("difficulty", sa.String(20)))
        batch.add_column(sa.Column("language", sa.String(10), nullable=False, server_default="en"))
        batch.add_column(sa.Column("duration_minutes", sa.Integer()))
        batch.add_column(sa.Column("target_competencies", sa.JSON(), server_default=sa.text("'[]'")))
        batch.add_column(sa.Column("config", sa.JSON(), server_default=sa.text("'{}'")))
        batch.add_column(sa.Column("evaluation_status", sa.String(30), nullable=False, server_default="not_started"))
        batch.add_column(sa.Column("version", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("started_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("completed_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("evaluated_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("cancelled_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("expires_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
        batch.create_foreign_key("fk_interviews_user_id_users", "users", ["user_id"], ["id"], ondelete="CASCADE")
    op.create_index("ix_interviews_user_id", "interviews", ["user_id"])
    op.create_index("ix_interviews_interview_type", "interviews", ["interview_type"])

    with op.batch_alter_table("questions") as batch:
        batch.add_column(sa.Column("user_id", sa.String(36)))
        batch.add_column(sa.Column("competency", sa.String(120)))
        batch.add_column(sa.Column("rationale", sa.Text()))
        batch.add_column(sa.Column("is_follow_up", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("parent_question_id", sa.Integer()))
        batch.add_column(sa.Column("follow_up_type", sa.String(40)))
        batch.add_column(sa.Column("asked_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("skipped_at", sa.DateTime(timezone=True)))
        batch.create_foreign_key("fk_questions_user_id_users", "users", ["user_id"], ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_questions_parent_question_id", "questions", ["parent_question_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_questions_user_id", "questions", ["user_id"])
    op.create_index("ix_questions_competency", "questions", ["competency"])

    with op.batch_alter_table("answers") as batch:
        batch.add_column(sa.Column("user_id", sa.String(36)))
        batch.add_column(sa.Column("source", sa.String(20), nullable=False, server_default="text"))
        batch.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
        batch.create_foreign_key("fk_answers_user_id_users", "users", ["user_id"], ["id"], ondelete="CASCADE")
    op.create_index("ix_answers_user_id", "answers", ["user_id"])

    with op.batch_alter_table("evaluations") as batch:
        batch.add_column(sa.Column("user_id", sa.String(36)))
        batch.add_column(sa.Column("confidence", sa.Float()))
        batch.add_column(sa.Column("evidence", sa.JSON(), server_default=sa.text("'[]'")))
        batch.add_column(sa.Column("missing_evidence", sa.JSON(), server_default=sa.text("'[]'")))
        batch.add_column(sa.Column("recommendation", sa.Text()))
        batch.add_column(sa.Column("prompt_id", sa.String(80)))
        batch.add_column(sa.Column("prompt_version", sa.Integer()))
        batch.create_foreign_key("fk_evaluations_user_id_users", "users", ["user_id"], ["id"], ondelete="CASCADE")
    op.create_index("ix_evaluations_user_id", "evaluations", ["user_id"])

    with op.batch_alter_table("resumes") as batch:
        batch.add_column(sa.Column("user_id", sa.String(36)))
        batch.add_column(sa.Column("filename", sa.String(255)))
        batch.add_column(sa.Column("content_type", sa.String(120)))
        batch.add_column(sa.Column("size_bytes", sa.BigInteger()))
        batch.add_column(sa.Column("sha256", sa.String(64)))
        batch.add_column(sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
        batch.alter_column("interview_id", existing_type=sa.Integer(), nullable=True)
        batch.create_foreign_key("fk_resumes_user_id_users", "users", ["user_id"], ["id"], ondelete="CASCADE")
    op.create_index("ix_resumes_user_id", "resumes", ["user_id"])
    op.create_index("ix_resumes_sha256", "resumes", ["sha256"])

    with op.batch_alter_table("hr_interviews") as batch:
        batch.add_column(sa.Column("user_id", sa.String(36)))
        batch.add_column(sa.Column("organization_id", sa.String(36)))
        batch.add_column(sa.Column("scenario_type", sa.String(40), nullable=False, server_default="technical_screening"))
        batch.create_foreign_key("fk_hr_interviews_user_id_users", "users", ["user_id"], ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_hr_interviews_organization_id", "organizations", ["organization_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_hr_interviews_user_id", "hr_interviews", ["user_id"])
    op.create_index("ix_hr_interviews_organization_id", "hr_interviews", ["organization_id"])

    # ------------------------------------------------------------------
    # Reports, evidence, coaching, performance
    # ------------------------------------------------------------------
    op.create_table(
        "interview_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("interview_id", sa.Integer(), sa.ForeignKey("interviews.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("overall_score", sa.Float()),
        sa.Column("technical_score", sa.Float()),
        sa.Column("communication_score", sa.Float()),
        sa.Column("summary", sa.Text()),
        sa.Column("strengths", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("weaknesses", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("recommendations", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("competency_profile", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("prompt_id", sa.String(80)),
        sa.Column("prompt_version", sa.Integer()),
        sa.Column("generated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_interview_reports_user_id", "interview_reports", ["user_id"])

    op.create_table(
        "competency_evaluations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("interview_id", sa.Integer(), sa.ForeignKey("interviews.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="CASCADE")),
        sa.Column("answer_id", sa.Integer(), sa.ForeignKey("answers.id", ondelete="CASCADE")),
        sa.Column("competency", sa.String(120), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("evidence", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("missing_evidence", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("recommendation", sa.Text()),
        sa.Column("prompt_id", sa.String(80)),
        sa.Column("prompt_version", sa.Integer()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("score >= 1 AND score <= 5", name="ck_competency_evaluations_score_range"),
    )
    op.create_index("ix_competency_evaluations_user_id", "competency_evaluations", ["user_id"])
    op.create_index("ix_competency_evaluations_interview_id", "competency_evaluations", ["interview_id"])
    op.create_index("ix_competency_evaluations_question_id", "competency_evaluations", ["question_id"])
    op.create_index("ix_competency_evaluations_answer_id", "competency_evaluations", ["answer_id"])
    op.create_index("ix_competency_evaluations_competency", "competency_evaluations", ["competency"])

    op.create_table(
        "coaching_plans",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("source_interview_id", sa.Integer(), sa.ForeignKey("interviews.id", ondelete="SET NULL")),
        sa.Column("target_role", sa.String(200)),
        sa.Column("summary", sa.Text()),
        sa.Column("focus_competencies", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("verified_capabilities", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("ai_suggestions", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        *_timestamps(),
    )
    op.create_index("ix_coaching_plans_user_id", "coaching_plans", ["user_id"])
    op.create_index("ix_coaching_plans_status", "coaching_plans", ["status"])

    op.create_table(
        "coaching_plan_items",
        _uuid_pk(),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("coaching_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("competency", sa.String(120), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("current_level", sa.String(40)),
        sa.Column("target_level", sa.String(40)),
        sa.Column("activities", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("exercises", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("estimated_effort", sa.String(80)),
        sa.Column("completion_criteria", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_coaching_plan_items_plan_id", "coaching_plan_items", ["plan_id"])
    op.create_index("ix_coaching_plan_items_status", "coaching_plan_items", ["status"])

    op.create_table(
        "coaching_progress",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("coaching_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", sa.String(36), sa.ForeignKey("coaching_plan_items.id", ondelete="SET NULL")),
        sa.Column("note", sa.Text()),
        sa.Column("evidence", sa.Text()),
        sa.Column("progress_percent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_coaching_progress_user_id", "coaching_progress", ["user_id"])
    op.create_index("ix_coaching_progress_plan_id", "coaching_progress", ["plan_id"])

    op.create_table(
        "performance_milestones",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key", sa.String(80), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("meta", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("achieved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_performance_milestones_user_id", "performance_milestones", ["user_id"])
    op.create_index("ix_performance_milestones_user_key", "performance_milestones", ["user_id", "key"], unique=True)

    op.create_table(
        "interviewer_evaluations",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="SET NULL")),
        sa.Column("hr_interview_id", sa.String(36), sa.ForeignKey("hr_interviews.id", ondelete="SET NULL")),
        sa.Column("question_quality", sa.Float()),
        sa.Column("structure_score", sa.Float()),
        sa.Column("follow_up_score", sa.Float()),
        sa.Column("competency_coverage", sa.Float()),
        sa.Column("fairness_score", sa.Float()),
        sa.Column("feedback", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_interviewer_evaluations_user_id", "interviewer_evaluations", ["user_id"])
    op.create_index("ix_interviewer_evaluations_organization_id", "interviewer_evaluations", ["organization_id"])

    # ------------------------------------------------------------------
    # AI infrastructure
    # ------------------------------------------------------------------
    op.create_table(
        "llm_traces",
        _uuid_pk(),
        sa.Column("trace_id", sa.String(36), nullable=False),
        sa.Column("request_id", sa.String(36)),
        sa.Column("user_id", sa.String(36)),
        sa.Column("interview_id", sa.Integer()),
        sa.Column("job_id", sa.String(36)),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("model", sa.String(200), nullable=False),
        sa.Column("task_type", sa.String(60), nullable=False, server_default="general"),
        sa.Column("prompt_id", sa.String(80)),
        sa.Column("prompt_version", sa.Integer()),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="success"),
        sa.Column("error_category", sa.String(40)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_llm_traces_trace_id", "llm_traces", ["trace_id"])
    op.create_index("ix_llm_traces_provider", "llm_traces", ["provider"])
    op.create_index("ix_llm_traces_model", "llm_traces", ["model"])
    op.create_index("ix_llm_traces_task_type", "llm_traces", ["task_type"])
    op.create_index("ix_llm_traces_status", "llm_traces", ["status"])
    op.create_index("ix_llm_traces_created_provider", "llm_traces", ["created_at", "provider"])

    op.create_table(
        "prompt_templates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("prompt_id", sa.String(80), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("task_type", sa.String(60), nullable=False),
        sa.Column("system_instructions", sa.Text(), nullable=False),
        sa.Column("template", sa.Text(), nullable=False, server_default=""),
        sa.Column("variables", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("model_requirements", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("output_schema", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("changelog", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("created_by", sa.String(36)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("prompt_id", "version", name="uq_prompt_templates_id_version"),
    )
    op.create_index("ix_prompt_templates_prompt_id", "prompt_templates", ["prompt_id"])
    op.create_index("ix_prompt_templates_task_type", "prompt_templates", ["task_type"])
    op.create_index("ix_prompt_templates_status", "prompt_templates", ["status"])

    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("value", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("updated_by", sa.String(36)),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "jobs",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("type", sa.String(60), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column("payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("result", sa.JSON()),
        sa.Column("error", sa.Text()),
        sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("idempotency_key", sa.String(128)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_jobs_user_idempotency"),
    )
    op.create_index("ix_jobs_user_id", "jobs", ["user_id"])
    op.create_index("ix_jobs_type", "jobs", ["type"])
    op.create_index("ix_jobs_status", "jobs", ["status"])

    # ------------------------------------------------------------------
    # Advanced interview sessions
    # ------------------------------------------------------------------
    op.create_table(
        "coding_sessions",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("interview_id", sa.Integer(), sa.ForeignKey("interviews.id", ondelete="SET NULL")),
        sa.Column("language", sa.String(20), nullable=False),
        sa.Column("challenge", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("status", sa.String(20), nullable=False, server_default="in_progress"),
        sa.Column("code", sa.Text(), nullable=False, server_default=""),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        *_timestamps(),
    )
    op.create_index("ix_coding_sessions_user_id", "coding_sessions", ["user_id"])
    op.create_index("ix_coding_sessions_status", "coding_sessions", ["status"])

    op.create_table(
        "coding_submissions",
        _uuid_pk(),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("coding_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("language", sa.String(20), nullable=False),
        sa.Column("test_results", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("execution", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("evaluation", sa.JSON()),
        sa.Column("status", sa.String(20), nullable=False, server_default="submitted"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_coding_submissions_session_id", "coding_submissions", ["session_id"])
    op.create_index("ix_coding_submissions_user_id", "coding_submissions", ["user_id"])

    op.create_table(
        "system_design_sessions",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("interview_id", sa.Integer(), sa.ForeignKey("interviews.id", ondelete="SET NULL")),
        sa.Column("problem", sa.Text(), nullable=False),
        sa.Column("diagram", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("notes", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False, server_default="in_progress"),
        sa.Column("analysis", sa.JSON()),
        *_timestamps(),
    )
    op.create_index("ix_system_design_sessions_user_id", "system_design_sessions", ["user_id"])
    op.create_index("ix_system_design_sessions_status", "system_design_sessions", ["status"])

    op.create_table(
        "voice_sessions",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("interview_id", sa.Integer(), sa.ForeignKey("interviews.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("transcript", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("audio_object", sa.String(255)),
        sa.Column("audio_consent", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="0"),
        sa.Column("speech_feedback", sa.JSON()),
        *_timestamps(),
    )
    op.create_index("ix_voice_sessions_user_id", "voice_sessions", ["user_id"])
    op.create_index("ix_voice_sessions_status", "voice_sessions", ["status"])

    # ------------------------------------------------------------------
    # Career and assessments
    # ------------------------------------------------------------------
    op.create_table(
        "career_roadmaps",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("current_role", sa.String(200), nullable=False),
        sa.Column("target_role", sa.String(200), nullable=False),
        sa.Column("target_seniority", sa.String(40)),
        sa.Column("target_industry", sa.String(120)),
        sa.Column("timeline_months", sa.Integer()),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("summary", sa.Text()),
        sa.Column("skill_profile", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("gaps", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("generated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_career_roadmaps_user_id", "career_roadmaps", ["user_id"])
    op.create_index("ix_career_roadmaps_status", "career_roadmaps", ["status"])

    op.create_table(
        "roadmap_milestones",
        _uuid_pk(),
        sa.Column("roadmap_id", sa.String(36), sa.ForeignKey("career_roadmaps.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("skills", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("projects", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("interview_prep", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("assessment_checkpoint", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("evidence", sa.Text()),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_roadmap_milestones_roadmap_id", "roadmap_milestones", ["roadmap_id"])
    op.create_index("ix_roadmap_milestones_status", "roadmap_milestones", ["status"])

    op.create_table(
        "skill_assessments",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(200), nullable=False),
        sa.Column("seniority", sa.String(40), nullable=False),
        sa.Column("domain", sa.String(120)),
        sa.Column("assessment_type", sa.String(40), nullable=False, server_default="mixed"),
        sa.Column("status", sa.String(20), nullable=False, server_default="in_progress"),
        sa.Column("score", sa.Float()),
        sa.Column("confidence", sa.Float()),
        sa.Column("results", sa.JSON()),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_skill_assessments_user_id", "skill_assessments", ["user_id"])
    op.create_index("ix_skill_assessments_status", "skill_assessments", ["status"])

    op.create_table(
        "assessment_questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("assessment_id", sa.String(36), sa.ForeignKey("skill_assessments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("competency", sa.String(120), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("question_type", sa.String(30), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("correct_answer", sa.Text()),
        sa.Column("rubric", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_assessment_questions_assessment_id", "assessment_questions", ["assessment_id"])

    op.create_table(
        "assessment_responses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("assessment_id", sa.String(36), sa.ForeignKey("skill_assessments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("assessment_questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("response", sa.Text(), nullable=False),
        sa.Column("score", sa.Float()),
        sa.Column("feedback", sa.Text()),
        sa.Column("evidence", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_assessment_responses_assessment_id", "assessment_responses", ["assessment_id"])
    op.create_index("ix_assessment_responses_question_id", "assessment_responses", ["question_id"])

    op.create_table(
        "assessment_question_bank",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("role", sa.String(200), nullable=False),
        sa.Column("seniority", sa.String(40), nullable=False),
        sa.Column("competency", sa.String(120), nullable=False),
        sa.Column("question_type", sa.String(30), nullable=False, server_default="multiple_choice"),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("correct_answer", sa.Text()),
        sa.Column("rubric", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("reviewed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_assessment_bank_role", "assessment_question_bank", ["role"])
    op.create_index("ix_assessment_bank_seniority", "assessment_question_bank", ["seniority"])
    op.create_index("ix_assessment_bank_competency", "assessment_question_bank", ["competency"])

    # ------------------------------------------------------------------
    # HR workspace, billing, notifications
    # ------------------------------------------------------------------
    op.create_table(
        "interview_templates",
        _uuid_pk(),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE")),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("role", sa.String(200)),
        sa.Column("seniority", sa.String(40)),
        sa.Column("department", sa.String(120)),
        sa.Column("duration_minutes", sa.Integer()),
        sa.Column("competencies", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("stages", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("config", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        *_timestamps(),
    )
    op.create_index("ix_interview_templates_organization_id", "interview_templates", ["organization_id"])

    op.create_table(
        "question_library",
        _uuid_pk(),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE")),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(200)),
        sa.Column("competency", sa.String(120)),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("question_type", sa.String(40), nullable=False, server_default="behavioral"),
        sa.Column("difficulty", sa.String(20)),
        sa.Column("guidance", sa.Text()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_question_library_organization_id", "question_library", ["organization_id"])
    op.create_index("ix_question_library_role", "question_library", ["role"])
    op.create_index("ix_question_library_competency", "question_library", ["competency"])

    op.create_table(
        "competency_frameworks",
        _uuid_pk(),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE")),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("role", sa.String(200)),
        sa.Column("seniority", sa.String(40)),
        sa.Column("competencies", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_timestamps(),
    )
    op.create_index("ix_competency_frameworks_organization_id", "competency_frameworks", ["organization_id"])

    op.create_table(
        "subscription_plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.String(500)),
        sa.Column("features", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("quotas", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("price_monthly", sa.Float(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="IDR"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_subscription_plans_slug", "subscription_plans", ["slug"], unique=True)

    op.create_table(
        "subscriptions",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE")),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("current_period_start", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True)),
        *_timestamps(),
    )
    op.create_index("ix_subscriptions_user_id", "subscriptions", ["user_id"])
    op.create_index("ix_subscriptions_organization_id", "subscriptions", ["organization_id"])
    op.create_index("ix_subscriptions_status", "subscriptions", ["status"])

    op.create_table(
        "usage_events",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36)),
        sa.Column("organization_id", sa.String(36)),
        sa.Column("kind", sa.String(50), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False, server_default="1"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("meta", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_usage_events_user_id", "usage_events", ["user_id"])
    op.create_index("ix_usage_events_organization_id", "usage_events", ["organization_id"])
    op.create_index("ix_usage_events_kind", "usage_events", ["kind"])

    op.create_table(
        "notifications",
        _uuid_pk(),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", sa.String(50), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("sensitive", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.Column("pushed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_type", "notifications", ["type"])


def downgrade() -> None:
    # Remove the columns and foreign keys added to legacy tables first. The
    # new tables reference these legacy tables (and each other), so dropping
    # them before these constraints exist would fail with dependent objects.
    with op.batch_alter_table("hr_interviews") as batch:
        batch.drop_constraint("fk_hr_interviews_organization_id", type_="foreignkey")
        batch.drop_constraint("fk_hr_interviews_user_id_users", type_="foreignkey")
        batch.drop_column("scenario_type")
        batch.drop_column("organization_id")
        batch.drop_column("user_id")
    with op.batch_alter_table("resumes") as batch:
        batch.drop_constraint("fk_resumes_user_id_users", type_="foreignkey")
        batch.drop_column("updated_at")
        batch.drop_column("is_primary")
        batch.drop_column("sha256")
        batch.drop_column("size_bytes")
        batch.drop_column("content_type")
        batch.drop_column("filename")
        batch.drop_column("user_id")
        batch.alter_column("interview_id", existing_type=sa.Integer(), nullable=False)
    with op.batch_alter_table("evaluations") as batch:
        batch.drop_constraint("fk_evaluations_user_id_users", type_="foreignkey")
        for column in ("prompt_version", "prompt_id", "recommendation", "missing_evidence",
                       "evidence", "confidence", "user_id"):
            batch.drop_column(column)
    with op.batch_alter_table("answers") as batch:
        batch.drop_constraint("fk_answers_user_id_users", type_="foreignkey")
        for column in ("updated_at", "source", "user_id"):
            batch.drop_column(column)
    with op.batch_alter_table("questions") as batch:
        batch.drop_constraint("fk_questions_parent_question_id", type_="foreignkey")
        batch.drop_constraint("fk_questions_user_id_users", type_="foreignkey")
        for column in ("skipped_at", "asked_at", "follow_up_type", "parent_question_id",
                       "is_follow_up", "rationale", "competency", "user_id"):
            batch.drop_column(column)
    with op.batch_alter_table("interviews") as batch:
        batch.drop_constraint("fk_interviews_user_id_users", type_="foreignkey")
        for column in ("updated_at", "expires_at", "cancelled_at", "evaluated_at",
                       "completed_at", "started_at", "version", "evaluation_status",
                       "config", "target_competencies", "duration_minutes", "language",
                       "difficulty", "experience_level", "role", "company", "title",
                       "interview_type", "user_id"):
            batch.drop_column(column)

    for table in (
        "notifications", "usage_events", "subscriptions", "subscription_plans",
        "competency_frameworks", "question_library", "interview_templates",
        "assessment_question_bank", "assessment_responses", "assessment_questions",
        "skill_assessments", "roadmap_milestones", "career_roadmaps",
        "voice_sessions", "system_design_sessions", "coding_submissions", "coding_sessions",
        "jobs", "system_settings", "prompt_templates", "llm_traces",
        "interviewer_evaluations", "performance_milestones", "coaching_progress",
        "coaching_plan_items", "coaching_plans", "competency_evaluations",
        "interview_reports", "device_tokens", "audit_logs", "one_time_tokens",
        "oauth_accounts", "user_sessions", "organization_invitations",
        "organization_members", "organizations", "user_profiles", "users",
    ):
        op.drop_table(table)
