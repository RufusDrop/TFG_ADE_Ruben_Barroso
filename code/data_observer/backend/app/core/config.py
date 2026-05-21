from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_env_file() -> Path | None:
    current = Path(__file__).resolve()
    for parent in [current.parent, *current.parents]:
        candidate = parent / ".env"
        if candidate.exists():
            return candidate
    return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_find_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    db_host: str = Field(alias="DB_HOST")
    db_port: int = Field(alias="DB_PORT")
    db_user: str = Field(alias="DB_USER")
    db_password: str = Field(alias="DB_PASSWORD")
    db_name: str = Field(alias="DB_NAME")
    census_geom_table: str = Field(default="public.secciones_censales", alias="CENSUS_GEOM_TABLE")
    census_geom_column: str = Field(default="geom", alias="CENSUS_GEOM_COLUMN")
    census_id_column: str = Field(default="cusec", alias="CENSUS_ID_COLUMN")
    census_data_table: str = Field(default="public.merged_data", alias="CENSUS_DATA_TABLE")
    airbnb_table: str = Field(default="public.airbnb_listings", alias="AIRBNB_TABLE")
    median_surface_m2: float = Field(default=60.0, alias="MEDIAN_SURFACE_M2")

    @property
    def db_dsn(self) -> str:
        return (
            f"host={self.db_host} port={self.db_port} dbname={self.db_name} "
            f"user={self.db_user} password={self.db_password}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
