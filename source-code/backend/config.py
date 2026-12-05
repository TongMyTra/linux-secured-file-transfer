from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SECURETRANSFER_", env_file=".env", extra="ignore")

    ssh_host: str = ""
    ssh_port: int = 22
    ssh_user: str = ""
    sftp_user: str = ""
    ssh_key: Path | None = None
    ssh_known_hosts: Path | None = None
    api_token: str = ""
    audit_db: Path = Path("./data/audit.sqlite3")
    cors_origins: str = ""
    connect_timeout: float = 8.0

    @property
    def origins(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]


settings = Settings()
