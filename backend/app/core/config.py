from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import SecretStr,Field


class Settings(BaseSettings):
    app_name: str = "WoW Forever Companion API"
    environment: str = "development"
    database_url: str = "postgresql://wow:wow_dev_password@localhost:5432/wow_forever_companion"
    test_database_url: str | None = None
    frontend_origins: str = "http://localhost:5173"
    blizzard_client_id: SecretStr | None = None
    blizzard_client_secret: SecretStr | None = None
    blizzard_region: str = "us"
    blizzard_periodic_enabled: bool = False
    blizzard_refresh_seconds: int = Field(default=1800,ge=300,le=86400)
    blizzard_book_retention_days: int = Field(default=14,ge=7,le=30)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @property
    def frontend_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]


settings = Settings()

