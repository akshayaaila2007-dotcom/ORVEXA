"""Central configuration for ORVEXA.

All secrets come from environment variables (loaded from ``.env``).
Settings are re-read on every ``get_settings()`` call so the Settings page
(and tests) can change them at runtime.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

APP_NAME = "ORVEXA"
APP_TAGLINE = "AI-powered travel planning & optimisation"


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _env_float(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(float(_env(name, str(default))))
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    return _env(name, str(default)).lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    groq_api_key: str
    groq_model: str
    gemini_api_key: str
    gemini_model: str
    openweather_api_key: str
    ors_api_key: str
    use_osrm_fallback: bool
    overpass_url: str
    nominatim_url: str
    db_path: str
    request_timeout: float
    max_correction_rounds: int
    places_radius_km: int
    currency_symbol: str
    llm_enrichment: bool
    llm_temperature: float
    llm_max_tokens: int
    llm_seed: int
    user_agent: str

    @property
    def llm_api_key(self) -> str:
        return self.gemini_api_key if self.llm_provider == "gemini" else self.groq_api_key

    @property
    def llm_model(self) -> str:
        return self.gemini_model if self.llm_provider == "gemini" else self.groq_model

    @property
    def has_llm(self) -> bool:
        return bool(self.llm_api_key)

    @property
    def has_weather(self) -> bool:
        return bool(self.openweather_api_key)

    @property
    def has_ors(self) -> bool:
        return bool(self.ors_api_key)


def get_settings() -> Settings:
    provider = _env("LLM_PROVIDER", "groq").lower()
    if provider not in {"groq", "gemini"}:
        provider = "groq"
    db_path = _env("ORVEXA_DB_PATH", "data/orvexa.db")
    if not os.path.isabs(db_path):
        db_path = str(BASE_DIR / db_path)
    return Settings(
        llm_provider=provider,
        groq_api_key=_env("GROQ_API_KEY"),
        groq_model=_env("GROQ_MODEL", "llama-3.3-70b-versatile"),
        gemini_api_key=_env("GEMINI_API_KEY"),
        gemini_model=_env("GEMINI_MODEL", "gemini-2.0-flash"),
        openweather_api_key=_env("OPENWEATHER_API_KEY"),
        ors_api_key=_env("ORS_API_KEY"),
        use_osrm_fallback=_env_bool("ORVEXA_USE_OSRM_FALLBACK", True),
        overpass_url=_env("OVERPASS_URL", "https://overpass-api.de/api/interpreter"),
        nominatim_url=_env("NOMINATIM_URL", "https://nominatim.openstreetmap.org/search"),
        db_path=db_path,
        request_timeout=_env_float("ORVEXA_REQUEST_TIMEOUT", 20.0),
        max_correction_rounds=_env_int("ORVEXA_MAX_CORRECTION_ROUNDS", 2),
        places_radius_km=_env_int("ORVEXA_PLACES_RADIUS_KM", 20),
        currency_symbol=_env("ORVEXA_CURRENCY", "₹") or "₹",
        llm_enrichment=_env_bool("ORVEXA_LLM_ENRICHMENT", True),
        llm_temperature=_env_float("ORVEXA_LLM_TEMPERATURE", 0.2),
        llm_max_tokens=_env_int("ORVEXA_LLM_MAX_TOKENS", 2500),
        llm_seed=_env_int("ORVEXA_LLM_SEED", 42),
        user_agent=_env("ORVEXA_USER_AGENT", "ORVEXA-TravelPlanner/1.0 (college project)"),
    )


def mask_secret(value: str) -> str:
    """Show only the last 4 characters of a secret."""
    if not value:
        return "not set"
    return "•" * 8 + value[-4:] if len(value) > 6 else "•" * len(value)


def set_env_value(key: str, value: str, persist: bool = False) -> None:
    """Set an environment variable for this process; optionally write it to .env."""
    os.environ[key] = value
    if not persist:
        return
    env_path = BASE_DIR / ".env"
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    for i, line in enumerate(lines):
        if line.split("=", 1)[0].strip() == key:
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def provider_status() -> dict:
    """Human-readable configuration status for every external integration."""
    s = get_settings()
    return {
        "LLM (" + s.llm_provider + ")": bool(s.llm_api_key),
        "Weather (OpenWeather)": s.has_weather,
        "Routing (OpenRouteService)": s.has_ors,
        "Routing fallback (OSRM demo)": s.use_osrm_fallback,
        "Geocoding (OSM Nominatim)": True,
        "Places (OSM Overpass + Wikipedia)": True,
    }
