from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Threat intelligence providers
    ABUSEIPDB_API_KEY: str = ""
    ABUSEIPDB_CONFIDENCE_THRESHOLD: int = Field(default=80, ge=0, le=100)
    ABUSEIPDB_LIMIT: int = Field(default=100, ge=1, le=10000)
    CLOUDFLARE_API_TOKEN: str = ""
    NVIDIA_API_KEY: str = ""
    NVIDIA_BASE_URL: str = "https://integrate.api.nvidia.com/v1"
    NVIDIA_MODEL: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
    CLASSIFY_CACHE_TTL: int = Field(default=1800, ge=60)
    GEO_API_BASE: str = "http://ip-api.com/json"

    # Ingestion cadence (seconds)
    ATTACK_POLL_INTERVAL: int = Field(default=21600, ge=30)
    TRENDS_POLL_INTERVAL: int = Field(default=300, ge=30)
    CLOUDFLARE_TOP_POLL_INTERVAL: int = Field(default=120, ge=30)
    CLOUDFLARE_TOP_WINDOW: str = "1d"
    CLOUDFLARE_TOP_LIMIT: int = Field(default=25, ge=1, le=100)
    ARC_TTL_SECONDS: int = Field(default=600, ge=60)

    # Deployment
    ENABLE_ABUSEIPDB: bool = True
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"

    @property
    def cors_origins_list(self) -> list[str]:
        """Accept full origins or bare hostnames (e.g. Render's RENDER_EXTERNAL_HOSTNAME)."""
        origins = []
        for origin in self.CORS_ORIGINS.split(","):
            origin = origin.strip().rstrip("/")
            if not origin:
                continue
            if "://" not in origin:
                origin = f"https://{origin}"
            origins.append(origin)
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
