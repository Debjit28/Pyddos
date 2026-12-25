import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from config import get_settings
from services.store import get_recent_arcs, get_attack_stats, get_last_radar_update
from services.websocket_manager import manager

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        stats = get_attack_stats()
        await manager.send_personal(
            websocket,
            {
                "type": "init",
                "data": {
                    "arcs": [arc.model_dump(mode="json") for arc in get_recent_arcs(200)],
                    "stats": stats.model_dump(mode="json"),
                    "mode": "demo" if settings.USE_MOCK_DATA else "live",
                    "radar": {
                        "last_updated": (
                            get_last_radar_update().isoformat()
                            if get_last_radar_update()
                            else None
                        ),
                        "window": settings.CLOUDFLARE_TOP_WINDOW,
                        "source": "Cloudflare Radar (aggregated)",
                    },
                },
            },
        )

        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                logger.warning("Invalid JSON from WebSocket client, ignoring")
                continue
            if isinstance(msg, dict) and msg.get("type") == "ping":
                await manager.send_personal(websocket, {"type": "pong"})
                await manager.send_personal(
                    websocket,
                    {
                        "type": "stats_refresh",
                        "data": get_attack_stats().model_dump(mode="json"),
                    },
                )
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.warning("WebSocket error: %s", exc)
    finally:
        await manager.disconnect(websocket)
