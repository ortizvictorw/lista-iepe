from __future__ import annotations

from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    gemini_api_key: Optional[str] = Field(default=None, validation_alias="GEMINI_API_KEY")
    groq_api_key: Optional[str] = Field(default=None, validation_alias="GROQ_API_KEY")
    openrouter_api_key: Optional[str] = Field(default=None, validation_alias="OPENROUTER_API_KEY")

    default_temperature: float = Field(default=0.3, validation_alias="DEFAULT_TEMPERATURE")
    default_timeout_s: float = Field(default=20.0, validation_alias="DEFAULT_TIMEOUT_S")
    max_retries_per_provider: int = Field(default=1, validation_alias="MAX_RETRIES_PER_PROVIDER")

    gemini_model: str = Field(default="models/gemini-2.0-flash", validation_alias="GEMINI_MODEL")
    groq_model: str = Field(default="groq/compound-mini", validation_alias="GROQ_MODEL")
    openrouter_model: str = Field(default="mistralai/mistral-7b-instruct:free", validation_alias="OPENROUTER_MODEL")

    openrouter_base_url: str = Field(default="https://openrouter.ai/api/v1", validation_alias="OPENROUTER_BASE_URL")
    openrouter_http_referer: Optional[str] = Field(default=None, validation_alias="OPENROUTER_HTTP_REFERER")
    openrouter_title: Optional[str] = Field(default=None, validation_alias="OPENROUTER_TITLE")

    db_user_name: Optional[str] = Field(default=None, validation_alias="DB_USER_NAME")
    db_password: Optional[str] = Field(default=None, validation_alias="DB_PASSWORD")
    db_name: Optional[str] = Field(default=None, validation_alias="DB_NAME")
    db_host: str = Field(default="localhost", validation_alias="DB_HOST")
    db_port: int = Field(default=27017, validation_alias="DB_PORT")
    mongo_uri: Optional[str] = Field(default=None, validation_alias="MONGO_URI")

    jwt_secret: Optional[str] = Field(default=None, validation_alias="JWT_SECRET")
    puppeteer_cache_dir: Optional[str] = Field(default=None, validation_alias="PUPPETEER_CACHE_DIR")
    url_base_frontend: Optional[str] = Field(default=None, validation_alias="URL_BASE_FRONTEND")


@lru_cache
def get_settings() -> Settings:
    return Settings()
