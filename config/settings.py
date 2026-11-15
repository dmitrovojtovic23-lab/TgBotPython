from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    bot_token: str
    ai_api_key: str
    ai_base_url: str = "https://api.groq.com/openai/v1"
    ai_model: str = "openai/gpt-oss-120b"
    db_path: str = str(BASE_DIR / "bot_database.db")
    daily_free_limit: int = 5
    referral_bonus: int = 10
    admin_ids: str = "7509138519,2104649054"
    payment_card: str = "5375 4141 0000 0000"
    payment_bank: str = "Монобанк / ПриватБанк"
    payment_recipient: str = "Дмитро К."
    payment_tariffs: str = "50 грн = +50 запитів | 100 грн = Безліміт на 30 днів (або довільний донат)"

    # Резервні моделі ШІ (Failover / Fallback):
    fallback_models: str = "qwen/qwen3.8-27b,openai/gpt-oss-20b"

    # Опціональний ключ для відео/медіа (наприклад, Pollinations або інший провайдер):
    pollinations_api_key: str = ""

    @property
    def resolved_db_path(self) -> str:
        p = Path(self.db_path)
        if not p.is_absolute():
            return str(BASE_DIR / p)
        return str(p)

    # Додатковий резервний провайдер (наприклад, OpenAI або OpenRouter, опціонально):
    backup_ai_api_key: str = ""
    backup_ai_base_url: str = "https://api.openai.com/v1"
    backup_ai_model: str = "gpt-4o-mini"

    @property
    def admin_id_list(self) -> list[int]:
        if not self.admin_ids:
            return []
        return [int(x.strip()) for x in self.admin_ids.split(",") if x.strip().isdigit()]

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admin_id_list

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )


config = Settings()
