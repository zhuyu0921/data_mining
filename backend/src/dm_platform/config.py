from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    """Runtime configuration sourced from environment variables."""

    model_config = SettingsConfigDict(extra="ignore", env_file=".env")

    database_url: str | None = None
    database_host: str | None = None
    database_port: str | None = None
    database_name: str | None = None
    database_user: str | None = None
    database_password: str | None = None
    storage_root: str = "/var/lib/dm-platform"
    s3_endpoint: str | None = None
    s3_bucket: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    hub_internal_url: str | None = None
    hub_public_url: str = "http://localhost:8000"
    secret_key: str | None = None
    max_upload_size: int = 100 * 1024 * 1024
    max_sql_rows: int = 1000
    max_sql_response_bytes: int = 5 * 1024 * 1024

    @model_validator(mode="after")
    def _reject_missing_or_weak_production_secret(self) -> "Settings":
        if not self.database_configured and not self.hub_internal_url:
            return self
        if not self.secret_key or len(self.secret_key) < 32:
            raise ValueError(
                "SECRET_KEY must be set to at least 32 characters in production"
            )
        return self

    @property
    def database_configured(self) -> bool:
        """Whether any database setting is present, regardless of completeness."""
        return any(
            value is not None
            for value in (
                self.database_url,
                self.database_host,
                self.database_port,
                self.database_name,
                self.database_user,
                self.database_password,
            )
        )

    @property
    def s3_configured(self) -> bool:
        """Whether any optional S3 setting is present, regardless of completeness."""
        return any((self.s3_endpoint, self.s3_bucket, self.s3_access_key, self.s3_secret_key))

    @property
    def s3_complete(self) -> bool:
        """Whether all four S3 settings are present and non-empty."""
        return all((self.s3_endpoint, self.s3_bucket, self.s3_access_key, self.s3_secret_key))

    @property
    def hub_public_origin(self) -> str:
        """Return the normalized public Hub origin for cookie CSRF checks."""
        return self.hub_public_url.rstrip("/")

    def build_database_url(self) -> URL | str:
        """Return the database connection target or raise ValueError.

        ``database_url`` is an already-encoded complete URL override for external
        deployments. Otherwise component settings are combined with ``URL.create`` so
        operators never have to percent-encode passwords by hand.
        """
        if self.database_url:
            return self.database_url
        if not (self.database_host and self.database_user and self.database_name):
            raise ValueError("incomplete database configuration")
        try:
            port = int(self.database_port) if self.database_port else 5432
        except ValueError as exc:
            raise ValueError("invalid database port") from exc
        if not 1 <= port <= 65535:
            raise ValueError("invalid database port")
        return URL.create(
            "postgresql+psycopg",
            username=self.database_user,
            password=self.database_password,
            host=self.database_host,
            port=port,
            database=self.database_name,
        )

    @property
    def sqlalchemy_url(self) -> URL | str | None:
        """Return the connection target, or None when configuration is incomplete."""
        try:
            return self.build_database_url()
        except ValueError:
            return None


settings = Settings()
