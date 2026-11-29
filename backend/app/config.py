"""Environment-driven application settings."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "ResQWave"
    env: str = "dev"

    # PostgreSQL + PostGIS
    database_url: str = "postgresql+asyncpg://resqwave:resqwave@localhost:5432/resqwave"

    # Redis (cache + event bus); optional
    redis_url: str = "redis://localhost:6379/0"

    # Self-hosted OSRM routing
    osrm_url: str = "http://localhost:5000"
    osrm_profile: str = "driving"

    # CORS
    frontend_origin: str = "http://localhost:5173"

    # Hospital scoring weights (objective 3 + 6)
    w_time: float = 0.5
    w_beds: float = 0.25
    w_fac: float = 0.25
    w_fresh: float = 0.1
    freshness_ttl_seconds: int = 300

    # Continuous monitoring (objective 5)
    monitor_interval_seconds: float = 5.0
    deviation_threshold_m: float = 50.0
    eta_drift_threshold_s: float = 60.0
    reassessment_cooldown_seconds: float = 30.0
    # minimum score margin a rival hospital must beat the current one by (anti-flapping, objective 6)
    hospital_switch_margin: float = 0.05

    # Traffic signal / green-wave (objective 4)
    signal_corridor_m: float = 50.0
    greenwave_epsilon_s: float = 3.0
    crossing_time_s: float = 5.0

    # ETA fallback speed when no better estimate exists (m/s)
    fallback_speed_mps: float = 11.0  # ~40 km/h emergency corridor


settings = Settings()
