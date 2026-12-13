"""Database-backed prompt registry with versioning and activation."""
from __future__ import annotations

from dataclasses import dataclass
from string import Template

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.prompts.defaults import BUILTIN_PROMPTS, PromptDefinition
from app.core.errors import ConflictError, NotFoundError
from app.db.models.ai import PromptTemplate


@dataclass
class ResolvedPrompt:
    prompt_id: str
    version: int
    task_type: str
    system_instructions: str
    template: str
    output_schema: dict

    def render(self, variables: dict | None = None) -> str:
        if not self.template:
            return ""
        return Template(self.template).safe_substitute(**(variables or {}))


class PromptService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_active(self, prompt_id: str) -> ResolvedPrompt:
        row = (await self.db.execute(
            select(PromptTemplate).where(
                PromptTemplate.prompt_id == prompt_id,
                PromptTemplate.is_active.is_(True),
                PromptTemplate.status == "production",
            ).order_by(PromptTemplate.version.desc()).limit(1)
        )).scalar_one_or_none()
        if row is not None:
            return ResolvedPrompt(
                prompt_id=row.prompt_id,
                version=row.version,
                task_type=row.task_type,
                system_instructions=row.system_instructions,
                template=row.template,
                output_schema=row.output_schema or {},
            )
        builtin = BUILTIN_PROMPTS.get(prompt_id)
        if builtin is None:
            raise NotFoundError(f"Prompt {prompt_id!r} does not exist")
        return ResolvedPrompt(
            prompt_id=builtin.prompt_id,
            version=builtin.version,
            task_type=builtin.task_type,
            system_instructions=builtin.system_instructions,
            template=builtin.template,
            output_schema=builtin.output_schema,
        )

    async def list_versions(self, prompt_id: str) -> list[PromptTemplate]:
        return list((await self.db.execute(
            select(PromptTemplate).where(PromptTemplate.prompt_id == prompt_id)
            .order_by(PromptTemplate.version.desc())
        )).scalars().all())

    async def create_version(
        self,
        *,
        prompt_id: str,
        task_type: str,
        system_instructions: str,
        template: str = "",
        variables: list | None = None,
        output_schema: dict | None = None,
        model_requirements: dict | None = None,
        changelog: str | None = None,
        created_by: str | None = None,
        status: str = "draft",
        activate: bool = False,
    ) -> PromptTemplate:
        versions = await self.list_versions(prompt_id)
        next_version = (max((row.version for row in versions), default=0) + 1)
        row = PromptTemplate(
            prompt_id=prompt_id,
            version=next_version,
            task_type=task_type,
            system_instructions=system_instructions,
            template=template,
            variables=variables or [],
            output_schema=output_schema or {},
            model_requirements=model_requirements or {},
            changelog=changelog,
            created_by=created_by,
            status="production" if activate else status,
            is_active=activate,
        )
        if activate:
            await self.db.execute(
                update(PromptTemplate)
                .where(PromptTemplate.prompt_id == prompt_id)
                .values(is_active=False)
            )
        self.db.add(row)
        await self.db.commit()
        await self.db.refresh(row)
        return row

    async def activate(self, prompt_id: str, version: int) -> PromptTemplate:
        row = (await self.db.execute(
            select(PromptTemplate).where(
                PromptTemplate.prompt_id == prompt_id, PromptTemplate.version == version
            )
        )).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Prompt version not found")
        await self.db.execute(
            update(PromptTemplate)
            .where(PromptTemplate.prompt_id == prompt_id)
            .values(is_active=False)
        )
        row.is_active = True
        row.status = "production"
        await self.db.commit()
        await self.db.refresh(row)
        return row

    async def rollback(self, prompt_id: str, to_version: int | None = None) -> PromptTemplate:
        versions = await self.list_versions(prompt_id)
        if not versions:
            raise NotFoundError("No versions exist for this prompt")
        if to_version is None:
            active = next((row for row in versions if row.is_active), versions[0])
            previous = [row for row in versions if row.version < active.version]
            if not previous:
                raise ConflictError("There is no earlier version to roll back to.")
            target = previous[0]
        else:
            target = next((row for row in versions if row.version == to_version), None)
            if target is None:
                raise NotFoundError("Prompt version not found")
        return await self.activate(prompt_id, target.version)

    async def seed_defaults(self) -> int:
        """Create version 1 of each built-in prompt if the registry is empty."""
        created = 0
        for definition in BUILTIN_PROMPTS.values():
            existing = (await self.db.execute(
                select(PromptTemplate.id).where(PromptTemplate.prompt_id == definition.prompt_id).limit(1)
            )).scalar_one_or_none()
            if existing is not None:
                continue
            self.db.add(PromptTemplate(
                prompt_id=definition.prompt_id,
                version=definition.version,
                task_type=definition.task_type,
                system_instructions=definition.system_instructions,
                template=definition.template,
                variables=list(definition.variables),
                output_schema=definition.output_schema,
                model_requirements=definition.model_requirements,
                changelog=definition.changelog,
                status="production",
                is_active=True,
            ))
            created += 1
        if created:
            await self.db.commit()
        return created


def builtin_prompt(prompt_id: str) -> PromptDefinition | None:
    return BUILTIN_PROMPTS.get(prompt_id)