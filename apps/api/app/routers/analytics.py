from fastapi import APIRouter, Depends

from app.core.deps import CurrentUser, DbSession, enforce_general_rate_limit
from app.schemas.analytics import AnalyticsResponse
from app.services.analytics_service import compute_user_analytics

router = APIRouter(
    prefix="/v1/analytics",
    tags=["Analytics"],
    dependencies=[Depends(enforce_general_rate_limit)],
)


@router.get("", response_model=AnalyticsResponse)
async def get_analytics(user: CurrentUser, db: DbSession) -> AnalyticsResponse:
    return await compute_user_analytics(db, user.id)
