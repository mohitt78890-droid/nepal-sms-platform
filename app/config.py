from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator

class Settings(BaseSettings):
    app_name: str = "Nepal SMS Platform"
    database_url: str = "sqlite+aiosqlite:///./sms.db"
    sms_mode: str = "sandbox"
    sms_provider: str = "sparrow"
    sparrow_token: str = ""
    sparrow_sender: str = ""
    sparrow_base_url: str = "https://api.sparrowsms.com/v2"
    aakash_auth_token: str = ""
    aakash_base_url: str = "https://sms.aakashsms.com/sms/v3"
    laaffic_api_key: str = ""
    laaffic_api_secret: str = ""
    laaffic_app_id: str = ""
    laaffic_base_url: str = "https://api.laaffic.com/v3"
    api_key: str = ""
    sms_concurrency: int = 10
    sms_rate_per_second: float = 5.0
    webhook_secret: str = ""
    admin_username: str = "admin"
    admin_password: str = "changeme"
    secret_key: str = "dev-secret-change-me"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("database_url")
    @classmethod
    def _use_async_postgres_driver(cls, v: str) -> str:
        # Hosts like Railway/Render inject DATABASE_URL as postgres:// or
        # postgresql://, which SQLAlchemy's *async* engine can't use as-is.
        # Rewrite it to use the async psycopg (v3) driver automatically.
        if v.startswith("postgres://"):
            return "postgresql+psycopg://" + v[len("postgres://"):]
        if v.startswith("postgresql://"):
            return "postgresql+psycopg://" + v[len("postgresql://"):]
        return v

settings = Settings()
