import hmac
from fastapi import Request, HTTPException
from .config import settings


def check_credentials(username: str, password: str) -> bool:
    return hmac.compare_digest(username, settings.admin_username) and hmac.compare_digest(
        password, settings.admin_password
    )


def is_logged_in(request: Request) -> bool:
    return bool(request.session.get("authenticated"))


async def require_web_login(request: Request):
    """Dependency for page/API routes used by the website's own frontend."""
    if not is_logged_in(request):
        raise HTTPException(401, "Not logged in")
