from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Reads values from environment variables and the .env file (like Laravel's config + .env)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "TaskSense"
    # Matches compose.yaml.
    database_url: str = "postgresql+psycopg://tasksense:tasksense@localhost:5434/tasksense"

    # No default on purpose: the app must not start with a guessable signing key.
    jwt_secret_key: SecretStr = Field(min_length=32)
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30
    # Absolute cap: refreshing never extends a session beyond this.
    session_max_age_days: int = 90

    # Matches compose.yaml; slowapi falls back to in-process memory when Redis is down.
    rate_limit_storage_uri: str = "redis://localhost:6381/0"


settings = Settings()
