import httpx
from .base import SMSProvider

class AakashProvider(SMSProvider):
    def __init__(self, token: str, base_url: str):
        self.token = token
        self.base_url = base_url.rstrip("/")

    async def send(self, to: str, text: str, sender: str) -> dict:
        url = f"{self.base_url}/send"
        data = {"auth_token": self.token, "to": to, "text": text}
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, data=data)
            payload = response.json()
        accepted = response.status_code == 200 and not payload.get("error", True)
        provider_id = None
        if accepted:
            valid = payload.get("data", {}).get("valid", [])
            if valid:
                provider_id = str(valid[0].get("id"))
        return {
            "accepted": accepted,
            "provider_message_id": provider_id,
            "status": "SUBMITTED" if accepted else "FAILED",
            "error": None if accepted else str(payload)
        }
