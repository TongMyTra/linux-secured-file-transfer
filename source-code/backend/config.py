from pathlib import Path
import re
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SECURETRANSFER_", env_file=".env", extra="ignore")

    ssh_host: str = ""
    ssh_port: int = 22
    ssh_user: str = ""
    sftp_user: str = ""
    ssh_key: Path | None = None
    sftp_ssh_key: Path | None = None
    ssh_known_hosts: Path | None = None
    api_token: str = ""
    sftp_api_token: str = ""
    audit_db: Path = Path("./data/audit.sqlite3")
    cors_origins: str = ""
    connect_timeout: float = 8.0
    max_upload_bytes: int = Field(default=100 * 1024 * 1024, ge=1, le=500 * 1024 * 1024)

    @field_validator("ssh_key", "sftp_ssh_key", "ssh_known_hosts", mode="before")
    @classmethod
    def empty_path_is_unconfigured(cls, value: str | Path | None) -> str | Path | None:
        return None if value == "" else value

    @field_validator("ssh_host")
    @classmethod
    def valid_host(cls, value: str) -> str:
        value = value.strip()
        if value and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", value):
            raise ValueError("ssh_host must be an IPv4 address or DNS hostname")
        return value

    @field_validator("ssh_port")
    @classmethod
    def valid_port(cls, value: int) -> int:
        if not 1 <= value <= 65535:
            raise ValueError("ssh_port must be between 1 and 65535")
        return value

    @field_validator("ssh_user", "sftp_user")
    @classmethod
    def valid_login(cls, value: str) -> str:
        value = value.strip()
        if value and not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.-]*[$]?", value):
            raise ValueError("must be a valid Linux login name")
        return value

    @property
    def origins(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]


settings = Settings()
