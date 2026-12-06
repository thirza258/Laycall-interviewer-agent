"""Performance analytics endpoint."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security.deps import get_current_user
from app.db.models.identity import User
from app.db.session import get_db
from app.domains.performance.service import PerformanceService
from app.schemas.intelligence import PerformanceResponse

router = APIRouter(prefix="/api/v1/users", tags=["performance"])


@router.get("/me/performance", response_model=PerformanceResponse)
async def my_performance(db: AsyncSession = Depends(get_db),
                         user: User = Depends(get_current_user)):
    return await PerformanceService(db).summary(user.id)