import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    def __init__(self):
        self.bot_token: str = os.getenv("BOT_TOKEN", "")
        self.api_id: int = int(os.getenv("API_ID", "0"))
        self.api_hash: str = os.getenv("API_HASH", "")
        self.database_url: str = os.getenv(
            "DATABASE_URL",
            "postgresql+asyncpg://telescope:telescope@localhost:5432/telescope",
        )
        self.redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        self.embedding_model: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
        self.rerank_model: str = os.getenv("RERANK_MODEL", "BAAI/bge-reranker-base")
        self.gemini_api_key: str = os.getenv(
            "GEMINI_API_KEY", os.getenv("GOOGLE_API_KEY", "")
        )
        self.gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.embedding_dim: int = int(os.getenv("EMBEDDING_DIM", "1024"))


settings = Settings()
