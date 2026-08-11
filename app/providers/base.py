from abc import ABC, abstractmethod

class SMSProvider(ABC):
    @abstractmethod
    async def send(self, to: str, text: str, sender: str) -> dict:
        raise NotImplementedError
