from .sandbox import SandboxProvider
from .sparrow import SparrowProvider
from .aakash import AakashProvider
from ..config import settings

def get_provider():
    if settings.sms_mode.lower() != "live":
        return SandboxProvider()
    if settings.sms_provider.lower() == "sparrow":
        return SparrowProvider(settings.sparrow_token, settings.sparrow_base_url)
    if settings.sms_provider.lower() == "aakash":
        return AakashProvider(settings.aakash_auth_token, settings.aakash_base_url)
    raise ValueError("Unsupported SMS_PROVIDER")
