from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    jwt_secret: str
    reference_prefix: str = "GSS"
    model_config = SettingsConfigDict(extra="ignore")


settings = Settings()
