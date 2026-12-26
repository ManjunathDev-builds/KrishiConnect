import os
from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "KrishiConnect API"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "sqlite:///./krishiconnect.db"

    SECRET_KEY: str = "dev-only-change-in-production-use-64-char-random-string"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    CORS_ORIGINS: str = "http://localhost:8081,http://localhost:19006,http://localhost:3000"

    INITIAL_OWNER_EMAIL: str = "owner@krishiconnect.in"
    INITIAL_OWNER_PHONE: str = "+919000000000"
    INITIAL_OWNER_NAME: str = "KrishiConnect Admin"

    # Optional external AI provider configuration
    AI_PROVIDER: str = "local"
    AI_API_KEY: str | None = None

    model_config = SettingsConfigDict(
        env_file=os.getenv("ENV_FILE", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
