from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', extra='ignore')
    bot_token: str
    public_bot_username: str = ''
    webhook_base_url: str = ''
    webhook_secret: str
    database_url: str
    redis_url: str
    admin_ids: str = ''
    log_chat_id: int | None = None
    public_feed_chat_id: int | None = None
    bot_name: str = 'Stars & Gifts Market'
    min_topup: int = 1000
    max_topup: int = 1_000_000
    min_stars: int = 50
    cashback_percent: float = 2.0
    referral_bonus: int = 500
    support_username: str = ''
    start_animation_file_id: str = ''
    stars_animation_file_id: str = ''
    gift_animation_file_id: str = ''
    success_animation_file_id: str = ''
    ocr_enabled: bool = False

    @property
    def admin_id_list(self) -> List[int]:
        return [int(x.strip()) for x in self.admin_ids.split(',') if x.strip()]


    @property
    def resolved_webhook_base_url(self) -> str:
        # Render automatically exposes the public service URL through
        # RENDER_EXTERNAL_URL. Prefer it when WEBHOOK_BASE_URL is empty.
        import os
        return (self.webhook_base_url or os.getenv('RENDER_EXTERNAL_URL', '')).rstrip('/')

settings = Settings()
