import os
from pathlib import Path
from pydantic_settings import BaseSettings
from pydantic import ConfigDict
from typing import List

_OBSERVEX_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_DB = f"sqlite:///{(_OBSERVEX_ROOT / 'aethercloud.db').as_posix()}"


class Settings(BaseSettings):
    PROJECT_NAME: str = "AetherCloud AI — Multi-Agent Cloud Optimization Platform"
    PRODUCT_NAME: str = "AetherCloud AI"
    API_V1_STR: str = "/api/v1"

    DATABASE_URL: str = os.getenv("DATABASE_URL", _DEFAULT_DB)

    # Optional Generative AI LLM API Configuration (can also be configured via UI)
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "none")  # none | gemini | groq | openrouter | openai | ollama
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "")

    BACKEND_CORS_ORIGINS: List[str] = ["*"]

    model_config = ConfigDict(
        env_file=str(_OBSERVEX_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
