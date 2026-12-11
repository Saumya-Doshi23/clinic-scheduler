from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    database_url_unpooled: str = ""
    # No default on purpose: a guessable secret would let anyone forge login tokens.
    jwt_secret: str = Field(min_length=32)
    token_minutes: int = 60 * 8
    clinic_timezone: str = "Asia/Kolkata"

    @staticmethod
    def _plain(url: str) -> str:
        return url.replace("postgres://", "postgresql://", 1)

    @property
    def sqlalchemy_url(self) -> str:
        return self._plain(self.database_url).replace("postgresql://", "postgresql+psycopg://", 1)

    @property
    def listen_url(self) -> str:
        return self._plain(self.database_url_unpooled or self.database_url)


@lru_cache
def get_settings() -> Settings:
    return Settings()
