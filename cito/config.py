"""Environment configuration. Every deployment knob is a CITO_* variable."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from cito import __version__


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CITO_", extra="ignore")

    db_path: Path = Path("data/cito.rl")
    cache_dir: Path = Path("data/cache")
    offline: bool = False
    user_agent: str = ""
    contact_email: str = "advenmani@gmail.com"
    log_level: str = "INFO"
    rate_limit: str = "10/minute"
    repo_url: str = "https://github.com/venvennnn/citogenesis"

    def resolved_user_agent(self) -> str:
        if self.user_agent.strip():
            return self.user_agent.strip()
        return f"cito/{__version__} ({self.repo_url}; {self.contact_email})"

    def rate_limit_per_minute(self) -> int:
        raw = self.rate_limit.strip().lower()
        number, _, unit = raw.partition("/")
        if unit not in {"minute", "min"}:
            raise ValueError(f"CITO_RATE_LIMIT must look like 10/minute, got {self.rate_limit!r}")
        return int(number)


def get_settings() -> Settings:
    return Settings()
