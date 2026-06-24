from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    target_site_config_path: Path = Path("selectors/target_site.json")

    captcha_service: str = "2captcha"
    captcha_api_key: str
    captcha_poll_interval_seconds: float = 5.0
    captcha_timeout_seconds: float = 120.0

    proxy_pool_url: str | None = None
    proxy_rotation_interval_seconds: float = 300.0

    stealth_enabled: bool = True
    bot_concurrent_sessions: int = 1
    headless: bool = False

    redis_url: str = "redis://localhost:6379/0"

    auto_otp_enabled: bool = True
    otp_extraction_regex: str = r"\b(\d{4,8})\b"
    otp_wait_timeout_seconds: float = 180.0

    otp_webhook_secret: str
    otp_webhook_host: str = "0.0.0.0"
    otp_webhook_port: int = 8088

    auto_consent: bool = False


settings = Settings()
