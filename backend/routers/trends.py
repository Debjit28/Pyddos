from fastapi import APIRouter, Query, Request

from models.schemas import TrendSummary
from services.trend_cache import cached_http_trends, cached_layer3_summary

router = APIRouter()


@router.get("/http", response_model=TrendSummary)
async def get_http_trends(
    request: Request,
    period: str = Query(default="1h", pattern="^(1h|24h|7d)$"),
):
    return await cached_http_trends(period, request.app.state.http_client)


@router.get("/layer3")
async def get_layer3_summary(request: Request):
    return await cached_layer3_summary(request.app.state.http_client)
