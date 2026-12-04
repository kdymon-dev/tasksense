from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Reads values from environment variables and the .env file (like Laravel's config + .env)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "TaskSense"
    # Matches compose.yaml.
    database_url: str = "postgresql+psycopg://tasksense:tasksense@localhost:5434/tasksense"


settings = Settings()
