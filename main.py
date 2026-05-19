#!/usr/bin/env python3
"""
PersonaBot — Discord AI Roleplay Bot
MVP Entry Point (Fase 1)
"""

import logging
import sys

from bot.client import PersonaBot
from bot.proactive import ProactiveMessageScheduler
from config.settings import Settings
from llm.lm_studio import LMStudioClient
from memory.long_term import LongTermMemory
from persona.manager import PersonaManager

# ── Logging ──────────────────────────────────────────────────────────
LOG_FORMAT = "[%(asctime)s] [%(levelname)s] %(name)s: %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

logging.basicConfig(
    level=logging.INFO,
    format=LOG_FORMAT,
    datefmt=LOG_DATE_FORMAT,
)
logger = logging.getLogger(__name__)


def main():
    # ── Validasi Config ──────────────────────────────────────────────
    errors = Settings.validate()
    if errors:
        for err in errors:
            logger.error(err)
        print("\n❌ Config error! Perbaiki .env file lalu jalankan ulang.")
        print("   Lihat .env.example untuk referensi.\n")
        sys.exit(1)

    # ── Inisialisasi Komponen ────────────────────────────────────────
    logger.info("Initializing PersonaBot Fase 3...")

    # LM Studio Client
    lm_client = LMStudioClient(
        base_url=Settings.LM_STUDIO_URL,
        model=Settings.LM_STUDIO_MODEL,
        summary_model=Settings.LM_STUDIO_SUMMARY_MODEL,
        timeout=Settings.LM_STUDIO_TIMEOUT,
    )
    logger.info(f"LM Studio client: {Settings.LM_STUDIO_URL}")

    # Long-term Memory (ChromaDB)
    chroma_db = LongTermMemory(persist_directory=Settings.CHROMA_DB_PATH)
    logger.info(f"ChromaDB initialized at {Settings.CHROMA_DB_PATH}")

    # Persona Manager
    persona_manager = PersonaManager(default_name=Settings.DEFAULT_PERSONA_NAME)
    persona_manager.set_builder(lm_client, Settings.PERSONA_IMAGES_DIR)
    logger.info(f"Default persona: {Settings.DEFAULT_PERSONA_NAME}")

    # Discord Bot
    bot = PersonaBot()
    bot.lm_client = lm_client
    bot.persona_manager = persona_manager
    bot.ltm_client = chroma_db  # Add long-term memory client to bot

    # ── Health Check (non-blocking) ──────────────────────────────────
    logger.info("Checking connectivity...")
    if lm_client.health_check():
        logger.info("✅ LM Studio is reachable!")
    else:
        logger.warning(
            "⚠️  LM Studio tidak reachable. "
            f"Pastikan LM Studio berjalan di {Settings.LM_STUDIO_URL}"
        )

    if chroma_db.health_check():
        logger.info("✅ ChromaDB is reachable!")
    else:
        logger.warning("⚠️  ChromaDB tidak reachable.")

    # Proactive Messaging Scheduler
    proactive_scheduler = ProactiveMessageScheduler(
        rel_manager=None,
        inactive_threshold_hours=24,
    )
    bot.proactive_scheduler = proactive_scheduler
    logger.info("Proactive messaging scheduler initialized (24h threshold)")

    # ── Run Bot ──────────────────────────────────────────────────────
    logger.info("Starting Discord bot...")
    bot.run(Settings.DISCORD_TOKEN, log_handler=None)


if __name__ == "__main__":
    main()
