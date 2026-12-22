from pydantic_settings import BaseSettings
from typing import Optional, List


class Settings(BaseSettings):
    # Database
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "requirements_ai"
    db_user: str = "postgres"
    db_password: str = ""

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

    # Auth
    auth_enabled: bool = False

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
            f"postgresql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def allowed_models_list(self) -> List[str]:
        return [m.strip() for m in self.llm_allowed_models.split(",")]


settings = Settings()
