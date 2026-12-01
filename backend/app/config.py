from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://commerce:commerce@localhost:5433/commerce_mind"
    jwt_secret: str = "development-only-secret"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    qdrant_url: str = "http://localhost:6334"
    groq_api_key: str = ""
    groq_model: str = "llama-3.1-8b-instant"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"


settings = Settings()
