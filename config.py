"""Application configuration read from environment variables (.env supported)."""
import os

from dotenv import load_dotenv

from seed_data import DESK_NOW  # the desk's fixed clock; re-exported for time rules

load_dotenv()

JWT_SECRET = os.getenv("JWT_SECRET")
if not JWT_SECRET:
    raise RuntimeError("JWT_SECRET is not set. Copy .env.example to .env first.")

JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))
LLM_MODE = os.getenv("LLM_MODE", "mock")
CORS_ORIGIN = "http://localhost:5500"

__all__ = ["DESK_NOW", "JWT_SECRET", "JWT_ALGORITHM", "JWT_EXPIRE_MINUTES", "LLM_MODE", "CORS_ORIGIN"]
