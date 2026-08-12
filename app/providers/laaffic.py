import hashlib
import time
import httpx
from .base import SMSProvider


class LaafficProvider(SMSProvider):
    """
    Adapter for Laaffic (api.laaffic.com), a global SMS/voice/email platform.
    Unlike Sparrow/Aakash, Laaffic authenticates every request with a signed
    header rather than a static bearer token:
      Sign = MD5(api_key + api_secret + timestamp)
    and sends are always submitted through the batch endpoint (it also
    accepts a single recipient — there's no separate "single send" call
    needed for our use case).
    Docs: https://www.laaffic.com/api/sms/
    """

    def __init__(self, api_key: str, api_secret: str, app_id: str, base_url: str):
        self.api_key = api_key
        self.api_secret = api_secret
        self.app_id = app_id
        self.base_url = base_url.rstrip("/")

    def _signed_headers(self) -> dict:
        timestamp = str(int(time.time()))
        sign = hashlib.md5(
            f"{self.api_key}{self.api_secret}{timestamp}".encode("utf-8")
        ).hexdigest()
        return {
            "Content-Type": "application/json;charset=UTF-8",
            "Sign": sign,
            "Timestamp": timestamp,
            "Api-Key": self.api_key,
        }

    async def send(self, to: str, text: str, sender: str) -> dict:
        url = f"{self.base_url}/sendSms/batch"
        body = {
            "appId": self.app_id,
            "array": [
                {"numbers": to, "content": text, "senderId": sender or "", "orderId": ""}
            ],
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, json=body, headers=self._signed_headers())
            try:
                payload = response.json()
            except ValueError:
                return {
                    "accepted": False, "provider_message_id": None,
                    "status": "FAILED", "error": f"Non-JSON response: {response.text[:200]}"
                }

        accepted = response.status_code == 200 and str(payload.get("status")) == "0"
        provider_message_id = None
        if accepted:
            results = payload.get("array") or []
            if results:
                provider_message_id = str(results[0].get("msgId") or "") or None

        return {
            "accepted": accepted,
            "provider_message_id": provider_message_id,
            "status": "SUBMITTED" if accepted else "FAILED",
            "error": None if accepted else str(payload.get("reason") or payload),
        }
