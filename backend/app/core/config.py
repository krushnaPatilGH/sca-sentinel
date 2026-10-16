from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "SCA sentinel API"
    app_version: str = "0.1.0"
    database_url: str = (
        "postgresql+psycopg://scasentinel:devpassword"
        "@db:5432/scasentinel"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

settings = Settings()