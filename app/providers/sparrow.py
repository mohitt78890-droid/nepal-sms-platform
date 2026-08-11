import httpx
from .base import SMSProvider

class SparrowProvider(SMSProvider):
    def __init__(self, token: str, base_url: str):
        self.token = token
        self.base_url = base_url.rstrip("/")

    async def send(self, to: str, text: str, sender: str) -> dict:
        url = f"{self.base_url}/sms/"
        data = {"token": self.token, "from": sender, "to": to, "text": text}
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, data=data)
            payload = response.json()
        accepted = response.status_code == 200 and payload.get("response_code") == 200
        return {
            "accepted": accepted,
            "provider_message_id": None,
            "status": "SUBMITTED" if accepted else "FAILED",
            "error": None if accepted else str(payload)
        }
