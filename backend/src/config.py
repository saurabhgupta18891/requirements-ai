from urllib.parse import quote

from pydantic_settings import BaseSettings
from typing import Optional, List


class Settings(BaseSettings):
    # Database
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "requirements_ai"
    db_user: str = "postgres"
    db_password: str = ""
    db_sslmode: str = "prefer"  # use "require" for hosted databases such as Supabase

    # LLM
    litellm_base_url: Optional[str] = None
    litellm_master_key: Optional[str] = None
    llm_default_model: str = "gpt-4.1"
    llm_allowed_models: str = "gpt-4.1,gpt-4o,claude-sonnet-5"

    # Embeddings
    embeddings_model: str = "text-embedding-3-small"
    embeddings_dim: int = 1536

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""
    neo4j_database: str = "requirements"

    # Impact Analysis
    ia_service_enabled: bool = True
    ia_service_url: str = "http://localhost:8019"
    ia_service_jwt_secret: str = "change-this-secret"

    # Quality
    dedup_similarity_threshold: float = 0.85
    dedup_top_k: int = 5
    guidelines_compliance_threshold: float = 90.0
    max_regeneration_loops: int = 3
    batch_size: int = 5

    # Auth (Clerk). With auth_enabled=False every request is the single local user.
    auth_enabled: bool = False
    clerk_issuer: Optional[str] = None  # e.g. https://your-app.clerk.accounts.dev
    clerk_jwks_url: Optional[str] = None  # e.g. https://your-app.clerk.accounts.dev/.well-known/jwks.json
    clerk_authorized_parties: str = ""  # comma-separated frontend origins allowed in the token's `azp`

    # Billing (Stripe) and usage limits
    free_runs_per_month: int = 3
    stripe_secret_key: Optional[str] = None
    stripe_webhook_secret: Optional[str] = None
    stripe_price_individual: Optional[str] = None  # $29/month price id
    stripe_price_team: Optional[str] = None  # $99/month price id
    frontend_url: str = "http://localhost:5173"  # where Stripe sends users back to

    # CORS: comma-separated origins, or * (restrict in production)
    cors_origins: str = "*"

    # Logging
    debug: bool = False
    log_level: str = "INFO"

    # Observability
    langfuse_public_key: Optional[str] = None
    langfuse_secret_key: Optional[str] = None
    langfuse_host: str = "http://localhost:3000"

    model_config = {"env_file": ".env", "case_sensitive": False}

    @property
    def database_url(self) -> str:
        return (
            f"postgresql://{quote(self.db_user, safe='')}:{quote(self.db_password, safe='')}"  # passwords may contain @ : / #
            f"@{self.db_host}:{self.db_port}/{self.db_name}?sslmode={self.db_sslmode}"
        )

    @property
    def authorized_parties_list(self) -> List[str]:
        return [p.strip() for p in self.clerk_authorized_parties.split(",") if p.strip()]

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()] or ["*"]

    @property
    def allowed_models_list(self) -> List[str]:
        return [m.strip() for m in self.llm_allowed_models.split(",")]


settings = Settings()
