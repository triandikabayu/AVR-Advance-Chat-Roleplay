import logging

import discord
from discord.ext import commands

from config.settings import Settings
from mood.types import MoodType, MoodState

logger = logging.getLogger(__name__)


class PersonaBot(commands.Bot):
    """Custom Discord bot dengan state untuk PersonaBot."""

    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True

        super().__init__(
            command_prefix="!",
            intents=intents,
            activity=discord.Activity(
                type=discord.ActivityType.playing,
                name="Roleplay Mode 🎭",
            ),
        )

        # Akan di-set dari main.py setelah inisialisasi
        self.lm_client = None
        self.ltm_client = None  # Long-term memory client
        self.persona_manager = None
        self.memory_store: dict[int, object] = {}  # channel_id -> ShortTermMemory

        # Fase 3: Mood state per channel
        self.mood_store: dict[int, MoodState] = {}

        # Fase 3: Multi-agent sessions
        self.multi_agent_sessions: dict[int, object] = {}  # channel_id -> MultiAgentSession

        # Fase 3: Proactive messaging
        self.proactive_scheduler = None

    def get_mood(self, channel_id: int) -> MoodState:
        """Get or create mood state for channel."""
        if channel_id not in self.mood_store:
            self.mood_store[channel_id] = MoodState()
        return self.mood_store[channel_id]

    async def update_activity_status(self, mood: MoodType) -> None:
        """Update Discord activity status berdasarkan mood."""
        activity = discord.Activity(
            type=discord.ActivityType.playing,
            name=mood.status_text,
        )
        await self.change_presence(activity=activity)

    async def setup_hook(self):
        """Load cogs setelah bot siap."""
        await self.load_extension("bot.commands")
        await self.load_extension("bot.events")
        logger.info("Cogs loaded")

    async def on_ready(self):
        logger.info(f"Bot logged in as {self.user} (ID: {self.user.id})")
        await self.tree.sync()
        logger.info("Slash commands synced")
