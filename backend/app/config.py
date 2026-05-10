from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "InsuraCast BCP Evidence Package"
    environment: str = "local"
    api_host: str = "0.0.0.0"
    api_port: int = 8080
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    storage_backend: str = "local"
    local_storage_dir: str = "storage"
    database_url: str = "sqlite:///storage/insuracast.db"
    gcp_project_id: str | None = None
    gcp_location: str = "us-central1"
    gcs_bucket: str | None = None
    llm_provider: str = "mock"
    vertex_model: str = "gemini-1.5-pro"
    embedding_provider: str = "local"
    vector_store: str = "local"
    adk_model: str = "gemini-2.0-flash"
    auth_enabled: bool = False
    project_root: Path = Field(default_factory=lambda: Path(__file__).resolve().parents[2])

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def storage_path(self) -> Path:
        path = self.project_root / self.local_storage_dir
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
