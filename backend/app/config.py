from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    jwt_secret: str
    reference_prefix: str = "GSS"
    api_key: str = "change-me"
    n8n_send_webhook_url: str = "http://n8n:5678/webhook/send-approved-reply"
    demo_time_scale: float = Field(default=1, gt=0)
    llm_mode: Literal["ollama", "openai_compat", "mock"] = "ollama"
    llm_base_url: str = "http://host.docker.internal:11434"
    llm_model: str = "qwen2.5:3b-instruct"
    llm_api_key: str = ""
    cf_access_client_id: str = ""
    cf_access_client_secret: str = ""
    confidence_threshold: float = Field(default=0.65, ge=0, le=1)
    model_config = SettingsConfigDict(extra="ignore")


settings = Settings()
