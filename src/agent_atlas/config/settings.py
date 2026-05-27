from functools import lru_cache
from typing import Literal
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # OpenAI
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-nano"
    openai_embedding_model: str = "text-embedding-3-small"

    # Embedder
    embedder_type: Literal["nomic_ollama", "openai"] = "nomic_ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_embed_model: str = "nomic-embed-text"
    ollama_models_path: str = "/Users/mohanrajdavala/Desktop/NeysaAI/Projects/models"

    # Vector Store
    vector_store_type: Literal["qdrant"] = "qdrant"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "agent_atlas_kb"

    # Slack
    slack_bot_token: str = ""
    slack_app_token: str = ""
    slack_signing_secret: str = ""
    mohan_slack_user_id: str = ""
    slack_canvas_file_id: str = "F0AEJ4YBWDB"
    slack_workspace_id: str = "T0483ANAGLR"

    # RAG
    chunk_size: int = 512
    chunk_overlap: int = 64
    top_k_retrieval: int = 5
    confidence_threshold: float = 0.72

    # Scheduler
    rag_refresh_day: str = "fri"
    rag_refresh_hour: int = 15
    rag_refresh_minute: int = 0

    # Cache
    cache_max_size: int = 256
    cache_ttl_seconds: int = 300

    # Teams
    teams_enabled: bool = False
    teams_client_id: str = ""
    teams_tenant_id: str = ""
    # Public HTTPS URL for Graph webhooks, e.g. https://xxxx.ngrok.io/teams/webhook
    teams_notification_url: str = ""

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8080

    model_config = {"env_file": ".env", "case_sensitive": False}


@lru_cache()
def get_settings() -> Settings:
    return Settings()
