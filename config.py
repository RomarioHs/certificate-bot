from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Telegram ---
    bot_token: str
    bot_username: str = Field(
        description="Без @. Нужен для сборки deep-link в QR-коде"
    )
    superadmin_ids: list[int] = Field(
        default_factory=list,
        description="Главные администраторы. Задаются только здесь, не в БД",
    )

    # --- База данных ---
    db_path: Path = BASE_DIR / "data" / "bot.db"
    db_echo: bool = False

    # --- Файлы ---
    templates_dir: Path = BASE_DIR / "templates"
    fonts_dir: Path = BASE_DIR / "fonts"

    # --- Google Sheets ---
    google_credentials_path: Path = BASE_DIR / "credentials.json"
    google_spreadsheet_id: str = ""
    schedule_cache_ttl: int = Field(
        default=300, description="Секунды. Как часто перечитывать расписание"
    )

    # --- Бизнес-правила ---
    max_pending_requests: int = Field(
        default=1, description="Сколько необработанных заявок может висеть у юзера"
    )
    max_requests_per_day: int = 5
    certificate_lifetime_days: int | None = Field(
        default=None, description="None = бессрочно"
    )

    # --- Сертификаты ---
    default_minutes: dict[int, int] = Field(
        default={1: 60, 2: 40, 3: 20},
        description="Минуты по умолчанию для 1/2/3 места",
    )
    max_certificate_minutes: int = Field(
        default=600, description="Защита от опечатки при выдаче"
    )

    # --- Прочее ---
    timezone: str = "Europe/Moscow"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("superadmin_ids", mode="before")
    @classmethod
    def parse_superadmin_ids(cls, v):
        """Разрешает форматы: 123 | 123,456 | [123, 456]"""
        if isinstance(v, int):
            return [v]
        if isinstance(v, str):
            return [int(x) for x in v.replace(" ", "").split(",") if x]
        return v

    @property
    def database_url(self) -> str:
        return f"sqlite+aiosqlite:///{self.db_path}"

    @property
    def sync_database_url(self) -> str:
        """Для Alembic — он работает синхронно"""
        return f"sqlite:///{self.db_path}"

    def certificate_deeplink(self, public_id: str) -> str:
        return f"https://t.me/{self.bot_username}?start=cert_{public_id}"

    def ensure_dirs(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()