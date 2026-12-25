from fastapi import APIRouter

from config import get_settings
from services.store import get_all_arcs, get_last_radar_update

router = APIRouter()
settings = get_settings()


@router.get("/snapshot")
async def get_radar_snapshot():
    corridors = [a for a in get_all_arcs() if a.source == "cloudflare_radar"]
    last_updated = get_last_radar_update()
    return {
        "source": "Cloudflare Radar (aggregated)",
        "window": settings.CLOUDFLARE_TOP_WINDOW,
        "last_updated": last_updated.isoformat() if last_updated else None,
        "active_corridors": len(corridors),
        "configured": bool(settings.CLOUDFLARE_API_TOKEN),
        "enabled": not settings.USE_MOCK_DATA and bool(settings.CLOUDFLARE_API_TOKEN),
    }
