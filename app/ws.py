from collections import defaultdict
from fastapi import WebSocket


class ConnectionManager:
    """Tracks websocket clients per campaign and pushes live progress to them."""

    def __init__(self):
        self.active: dict[int, list[WebSocket]] = defaultdict(list)

    async def connect(self, campaign_id: int, websocket: WebSocket):
        await websocket.accept()
        self.active[campaign_id].append(websocket)

    def disconnect(self, campaign_id: int, websocket: WebSocket):
        if websocket in self.active[campaign_id]:
            self.active[campaign_id].remove(websocket)

    async def broadcast(self, campaign_id: int, data: dict):
        dead = []
        for ws in self.active.get(campaign_id, []):
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(campaign_id, ws)


manager = ConnectionManager()
