from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_secret_key: str
    api_v1_prefix: str = "/v1"

    database_url: str
    database_pool_size: int = 10
    database_max_overflow: int = 20

    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region: str = "eu-west-1"
    s3_raw_reports_bucket: str = "gridpulse-raw-reports"

    rate_limit_free: int = 30
    rate_limit_pro: int = 300
    rate_limit_enterprise: int = 3000

    scraper_user_agent: str = "GridPulseBot/1.0"
    neso_base_url: str = "https://www.niggrid.org"
    nerc_base_url: str = "https://www.nercng.org"


@lru_cache
def get_settings() -> Settings:
    return Settings()
