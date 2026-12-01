from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://commerce:commerce@localhost:5433/commerce_mind"
    jwt_secret: str = "development-only-secret"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    qdrant_url: str = "http://localhost:6334"
    qdrant_api_key: str = ""
    qdrant_collection_prefix: str = "commerce_mind"
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "https://commercemind-ai-1.onrender.com"
    )
    groq_api_key: str = ""
    groq_model: str = "llama-3.1-8b-instant"
    gemini_api_key: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768


settings = Settings()
