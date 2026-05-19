import os
from dotenv import load_dotenv

load_dotenv()


def get_int_env(key: str, default: int) -> int:
    val = os.getenv(key)
    if val is None:
        return default
    try:
        return int(val)
    except ValueError:
        return default


def get_float_env(key: str, default: float) -> float:
    val = os.getenv(key)
    if val is None:
        return default
    try:
        return float(val)
    except ValueError:
        return default


class Settings:
    # Discord
    DISCORD_TOKEN: str = os.getenv("DISCORD_TOKEN", "")

    # LM Studio
    LM_STUDIO_URL: str = os.getenv("LM_STUDIO_URL", "http://127.0.0.1:1234")
    LM_STUDIO_MODEL: str = os.getenv("LM_STUDIO_MODEL", "")
    LM_STUDIO_TIMEOUT: int = get_int_env("LM_STUDIO_TIMEOUT", 60)

    # Bot
    DEFAULT_PERSONA_NAME: str = os.getenv("DEFAULT_PERSONA_NAME", "Assistant")
    MAX_SHORT_TERM_MESSAGES: int = get_int_env("MAX_SHORT_TERM_MESSAGES", 20)

    # LM Studio - summarization
    LM_STUDIO_SUMMARY_MODEL: str = os.getenv("LM_STUDIO_SUMMARY_MODEL", "")

    # ChromaDB
    CHROMA_DB_PATH: str = os.getenv("CHROMA_DB_PATH", "./chroma_db")

    # Persona Images
    PERSONA_IMAGES_DIR: str = os.getenv("PERSONA_IMAGES_DIR", "./persona_images")

    # Fase 3: Proactive Messaging
    PROACTIVE_ENABLED: bool = os.getenv("PROACTIVE_ENABLED", "false").lower() == "true"
    PROACTIVE_INTERVAL_HOURS: int = get_int_env("PROACTIVE_INTERVAL_HOURS", 1)
    PROACTIVE_THRESHOLD_HOURS: int = get_int_env("PROACTIVE_THRESHOLD_HOURS", 24)

    # Fase 3: Relationship DB
    RELATIONSHIP_DB_PATH: str = os.getenv("RELATIONSHIP_DB_PATH", "./data/relationships.db")

    @classmethod
    def validate(cls) -> list[str]:
        errors: list[str] = []
        if not cls.DISCORD_TOKEN:
            errors.append("DISCORD_TOKEN tidak boleh kosong. Set di .env file.")
        return errors
