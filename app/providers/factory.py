from .sandbox import SandboxProvider
from .sparrow import SparrowProvider
from .aakash import AakashProvider
from .laaffic import LaafficProvider
from ..config import settings

def get_provider():
    if settings.sms_mode.lower() != "live":
        return SandboxProvider()
    if settings.sms_provider.lower() == "sparrow":
        return SparrowProvider(settings.sparrow_token, settings.sparrow_base_url)
    if settings.sms_provider.lower() == "aakash":
        return AakashProvider(settings.aakash_auth_token, settings.aakash_base_url)
    if settings.sms_provider.lower() == "laaffic":
        return LaafficProvider(
            settings.laaffic_api_key, settings.laaffic_api_secret,
            settings.laaffic_app_id, settings.laaffic_base_url,
        )
    raise ValueError("Unsupported SMS_PROVIDER")
