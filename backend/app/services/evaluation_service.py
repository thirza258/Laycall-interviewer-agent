import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.evaluation import Evaluation
from app.schemas.agents import AnswerEvaluation

logger = logging.getLogger(__name__)


class EvaluationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def save_evaluation(
        self,
        answer_id: int,
        evaluation: AnswerEvaluation,
        *,
        user_id: str | None = None,
        prompt_id: str = "answer_evaluation",
        prompt_version: int = 1,
    ) -> Evaluation:
        """Persist an evaluation. Re-evaluating an already-scored answer is a conflict."""
        existing = await self.db.execute(
            select(Evaluation).where(Evaluation.answer_id == answer_id)
        )
        if existing.scalar_one_or_none():
            logger.warning("Evaluation already exists for answer %s", answer_id)
            raise ValueError("Evaluation already exists for this answer")

        evidence = getattr(evaluation, "evidence", None)
        evidence = (
            [item.model_dump() if hasattr(item, "model_dump") else item for item in evidence]
            if isinstance(evidence, list) else []
        )
        missing = getattr(evaluation, "missing_evidence", None)
        missing = (
            [str(item) for item in missing] if isinstance(missing, list) else []
        )
        confidence = getattr(evaluation, "confidence", None)
        confidence = float(confidence) if isinstance(confidence, (int, float)) else None
        recommendation = getattr(evaluation, "recommendation", None)
        recommendation = recommendation if isinstance(recommendation, str) else None
        new_eval = Evaluation(
            user_id=user_id,
            answer_id=answer_id,
            technical_score=evaluation.technical_score,
            communication_score=evaluation.communication_score,
            feedback=evaluation.feedback,
            confidence=confidence,
            evidence=evidence,
            missing_evidence=missing,
            recommendation=recommendation,
            prompt_id=prompt_id,
            prompt_version=prompt_version,
        )
        self.db.add(new_eval)
        await self.db.commit()
        await self.db.refresh(new_eval)
        logger.info("Evaluation saved: answer=%s tech=%s", answer_id, evaluation.technical_score)
        return new_eval