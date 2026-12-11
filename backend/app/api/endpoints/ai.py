"""AI configuration, model registry, prompt administration and operations metrics."""
from __future__ import annotations

import statistics
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import settings as ai_settings
from app.ai.model_registry import list_models, provider_configured
from app.ai.prompts.defaults import BUILTIN_PROMPTS
from app.ai.prompts.registry import PromptService
from app.ai.providers.registry import configured_providers, get_provider
from app.core.errors import ValidationAppError
from app.core.security.ai_credentials import (
    InvalidAICredential,
    decrypt_openrouter_key,
    encrypt_openrouter_key,
    mask_openrouter_key,
)
from app.core.security.audit import record_audit
from app.core.security.deps import require_admin, require_verified_user
from app.db.models.ai import LLMTrace, PromptTemplate
from app.db.models.identity import User
from app.db.models.interview_report import InterviewReport
from app.db.session import get_db
from app.llm.client import get_openrouter_client

router = APIRouter(prefix="/api/v1/ai", tags=["AI configuration"])
admin_router = APIRouter(prefix="/api/v1/admin", tags=["Administration"])


class AIPreferencesUpdate(BaseModel):
    mode: str | None = Field(default=None, pattern="^(balanced|cost|quality|latency)$")
    default_model: str | None = None
    preferred_provider: str | None = None


class OpenRouterKeyUpdate(BaseModel):
    api_key: str = Field(min_length=16, max_length=520)


class AISettingsUpdate(BaseModel):
    task_models: dict[str, str] | None = None
    disallowed_models: list[str] | None = None
    default_model: str | None = None
    default_provider: str | None = None


class PromptVersionCreate(BaseModel):
    task_type: str = Field(max_length=60)
    system_instructions: str = Field(min_length=10, max_length=50000)
    template: str = Field(default="", max_length=50000)
    variables: list[str] = Field(default_factory=list)
    output_schema: dict = Field(default_factory=dict)
    model_requirements: dict = Field(default_factory=dict)
    changelog: str | None = Field(default=None, max_length=2000)
    activate: bool = False


@router.get("/providers")
async def providers(user: User = Depends(require_verified_user)):
    names = ["openrouter", "openai", "anthropic", "gemini", "ollama"]
    return {
        "providers": [
            {
                "name": name,
                "configured": provider_configured(name),
                "capabilities": _provider_capabilities(name),
            }
            for name in names
        ],
        "configured": configured_providers(),
    }


def _provider_capabilities(name: str) -> dict:
    try:
        return get_provider(name).capabilities.as_dict()
    except Exception:
        return {}


@router.get("/models")
async def models(provider: str | None = Query(None), user: User = Depends(require_verified_user)):
    items = []
    for spec in list_models(provider):
        item = spec.as_dict()
        item["available"] = spec.available and provider_configured(spec.provider) and ai_settings.is_model_allowed(spec.model_id)
        items.append(item)
    return {"models": items}


@router.get("/settings")
async def get_ai_settings(user: User = Depends(require_verified_user)):
    routing = ai_settings.get_routing()
    preferences = (user.profile.ai_preferences if user.profile else {}) or {}
    return {
        "routing": routing,
        "preferences": preferences,
        "providers": configured_providers(),
    }


@router.patch("/preferences")
async def update_preferences(payload: AIPreferencesUpdate, db: AsyncSession = Depends(get_db),
                             user: User = Depends(require_verified_user)):
    if user.profile is None:
        from app.db.models.identity import UserProfile
        user.profile = UserProfile(user_id=user.id)
        db.add(user.profile)
    preferences = dict(user.profile.ai_preferences or {})
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            preferences[field] = value
    if preferences.get("default_model"):
        available = {m.model_id for m in list_models() if provider_configured(m.provider)}
        if preferences["default_model"] not in available:
            raise ValidationAppError("The selected model is not available.")
    user.profile.ai_preferences = preferences
    await db.commit()
    return {"preferences": preferences}


def _openrouter_key_status(user: User) -> dict:
    from app.core.config import get_settings

    profile = user.profile
    encrypted = profile.openrouter_api_key_encrypted if profile else None
    decrypted = decrypt_openrouter_key(encrypted)
    settings = get_settings()
    server_key = settings.OPENROUTER_API_KEY
    return {
        "configured": decrypted is not None,
        "masked_key": mask_openrouter_key(decrypted) if decrypted else None,
        "server_fallback_available": bool(
            server_key and server_key != "your_default_api_key"
        ),
    }


@router.get("/openrouter-key")
async def get_openrouter_key(user: User = Depends(require_verified_user)):
    """Return only key metadata — the credential itself is never echoed."""
    return _openrouter_key_status(user)


@router.put("/openrouter-key")
async def save_openrouter_key(
    payload: OpenRouterKeyUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verified_user),
):
    if user.profile is None:
        from app.db.models.identity import UserProfile
        user.profile = UserProfile(user_id=user.id)
        db.add(user.profile)
    try:
        encrypted = encrypt_openrouter_key(payload.api_key)
    except InvalidAICredential as exc:
        raise ValidationAppError(str(exc)) from exc
    user.profile.openrouter_api_key_encrypted = encrypted
    await record_audit(db, action="user.openrouter_key.updated", user_id=user.id)
    await db.commit()
    await db.refresh(user)
    return _openrouter_key_status(user)


@router.delete("/openrouter-key")
async def delete_openrouter_key(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_verified_user),
):
    if user.profile is not None:
        user.profile.openrouter_api_key_encrypted = None
    await record_audit(db, action="user.openrouter_key.removed", user_id=user.id)
    await db.commit()
    await db.refresh(user)
    return _openrouter_key_status(user)


@admin_router.get("/ai/settings")
async def admin_get_ai_settings(user: User = Depends(require_admin)):
    return ai_settings.get_routing()


@admin_router.patch("/ai/settings")
async def admin_update_ai_settings(payload: AISettingsUpdate, db: AsyncSession = Depends(get_db),
                                   user: User = Depends(require_admin)):
    current = ai_settings.get_routing()
    data = payload.model_dump(exclude_unset=True)
    merged = {
        "task_models": data.get("task_models", current.get("task_models", {})),
        "disallowed_models": data.get("disallowed_models", current.get("disallowed_models", [])),
        "default_model": data.get("default_model", current.get("default_model")),
        "default_provider": data.get("default_provider", current.get("default_provider")),
    }
    known_models = {m.model_id for m in list_models()}
    unknown = [model for model in [*merged["task_models"].values(), merged.get("default_model")] if model and model not in known_models]
    if unknown:
        raise ValidationAppError(f"Unknown model(s): {', '.join(sorted(set(unknown)))}")
    await ai_settings.save_routing(db, merged, updated_by=user.id)
    return ai_settings.get_routing()


@admin_router.get("/ai/providers/health")
async def provider_health(user: User = Depends(require_admin)):
    return {"providers": await get_openrouter_client().health_check()}


@admin_router.get("/prompts")
async def list_prompts(db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)):
    rows = (await db.execute(select(PromptTemplate).order_by(PromptTemplate.prompt_id, PromptTemplate.version.desc()))).scalars().all()
    registered = {row.prompt_id for row in rows}
    return {
        "prompts": [
            {
                "prompt_id": row.prompt_id,
                "version": row.version,
                "task_type": row.task_type,
                "status": row.status,
                "is_active": row.is_active,
                "changelog": row.changelog,
                "created_at": row.created_at,
            }
            for row in rows
        ],
        "builtin_only": [
            {"prompt_id": key, "version": value.version, "task_type": value.task_type}
            for key, value in BUILTIN_PROMPTS.items() if key not in registered
        ],
    }


@admin_router.get("/prompts/{prompt_id}/versions")
async def prompt_versions(prompt_id: str, db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_admin)):
    rows = await PromptService(db).list_versions(prompt_id)
    return {"prompt_id": prompt_id, "versions": [
        {
            "version": row.version, "task_type": row.task_type, "status": row.status,
            "is_active": row.is_active, "changelog": row.changelog,
            "system_instructions": row.system_instructions, "template": row.template,
            "variables": row.variables, "output_schema": row.output_schema,
            "created_at": row.created_at,
        }
        for row in rows
    ]}


@admin_router.post("/prompts/{prompt_id}/versions", status_code=201)
async def create_prompt_version(prompt_id: str, payload: PromptVersionCreate,
                                db: AsyncSession = Depends(get_db),
                                user: User = Depends(require_admin)):
    row = await PromptService(db).create_version(
        prompt_id=prompt_id,
        task_type=payload.task_type,
        system_instructions=payload.system_instructions,
        template=payload.template,
        variables=payload.variables,
        output_schema=payload.output_schema,
        model_requirements=payload.model_requirements,
        changelog=payload.changelog,
        created_by=user.id,
        activate=payload.activate,
    )
    return {"prompt_id": row.prompt_id, "version": row.version, "is_active": row.is_active}


@admin_router.post("/prompts/{prompt_id}/versions/{version}/activate")
async def activate_prompt_version(prompt_id: str, version: int, db: AsyncSession = Depends(get_db),
                                  user: User = Depends(require_admin)):
    row = await PromptService(db).activate(prompt_id, version)
    return {"prompt_id": row.prompt_id, "version": row.version, "is_active": row.is_active}


@admin_router.post("/prompts/{prompt_id}/rollback")
async def rollback_prompt(prompt_id: str, to_version: int | None = Query(None),
                          db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_admin)):
    row = await PromptService(db).rollback(prompt_id, to_version)
    return {"prompt_id": row.prompt_id, "version": row.version, "is_active": row.is_active}


@admin_router.get("/ai/operations")
async def ai_operations(days: int = Query(7, ge=1, le=90), db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_admin)):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (await db.execute(
        select(LLMTrace).where(LLMTrace.created_at >= since).order_by(LLMTrace.created_at.desc()).limit(50000)
    )).scalars().all()
    total = len(rows)
    successes = sum(1 for row in rows if row.status == "success")
    retries = sum(1 for row in rows if row.retry_count > 0)
    latencies = sorted(row.latency_ms for row in rows)

    def percentile(p: float) -> float:
        if not latencies:
            return 0.0
        index = min(len(latencies) - 1, max(0, int(round((p / 100) * (len(latencies) - 1)))))
        return round(latencies[index], 1)

    by_provider: dict[str, dict] = {}
    by_model: dict[str, dict] = {}
    by_task: dict[str, dict] = {}
    for row in rows:
        for bucket, key in ((by_provider, row.provider), (by_model, row.model), (by_task, row.task_type)):
            entry = bucket.setdefault(key, {"requests": 0, "failures": 0, "tokens": 0, "cost_usd": 0.0})
            entry["requests"] += 1
            entry["failures"] += 1 if row.status != "success" else 0
            entry["tokens"] += row.input_tokens + row.output_tokens
            entry["cost_usd"] = round(entry["cost_usd"] + row.estimated_cost_usd, 6)

    completed_reports = (await db.execute(
        select(InterviewReport).where(InterviewReport.generated_at >= since)
    )).scalars().all()
    total_cost = sum(row.estimated_cost_usd for row in rows)
    return {
        "window_days": days,
        "requests": total,
        "successes": successes,
        "failure_rate": round((total - successes) / total, 4) if total else 0.0,
        "retry_rate": round(retries / total, 4) if total else 0.0,
        "latency_avg_ms": round(statistics.fmean(latencies), 1) if latencies else 0.0,
        "latency_p50_ms": percentile(50),
        "latency_p95_ms": percentile(95),
        "tokens": sum(row.input_tokens + row.output_tokens for row in rows),
        "estimated_cost_usd": round(total_cost, 6),
        "completed_interviews": len(completed_reports),
        "cost_per_completed_interview_usd": round(total_cost / len(completed_reports), 6) if completed_reports else None,
        "by_provider": by_provider,
        "by_model": by_model,
        "by_task": by_task,
    }