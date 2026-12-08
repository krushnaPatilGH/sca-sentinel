from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "SCA sentinel API"
    app_version: str = "0.1.0"
    database_url: str # given by the env var or .env file

    require_auth: bool = False
    secure_cookies: bool = False
    embedded_worker: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

settings = Settings()
