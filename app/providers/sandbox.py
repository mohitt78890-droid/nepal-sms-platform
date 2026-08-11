class SandboxProvider:
    async def send(self, to: str, text: str, sender: str) -> dict:
        return {
            "accepted": True,
            "provider_message_id": "SANDBOX-" + to[-6:],
            "status": "DELIVERED",
            "error": None
        }
