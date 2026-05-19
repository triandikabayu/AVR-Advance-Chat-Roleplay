from enum import Enum
from typing import Optional

import discord


class MoodType(Enum):
    """6 mood categories untuk PersonaBot."""

    HAPPY = "happy"
    NEUTRAL = "neutral"
    SAD = "sad"
    ANGRY = "angry"
    PLAYFUL = "playful"
    EMBARRASSED = "embarrassed"

    @property
    def emoji(self) -> str:
        return {
            MoodType.HAPPY: "😊",
            MoodType.NEUTRAL: "😐",
            MoodType.SAD: "😢",
            MoodType.ANGRY: "😡",
            MoodType.PLAYFUL: "😏",
            MoodType.EMBARRASSED: "😳",
        }[self]

    @property
    def discord_color(self) -> discord.Color:
        return {
            MoodType.HAPPY: discord.Color.green(),
            MoodType.NEUTRAL: discord.Color.blue(),
            MoodType.SAD: discord.Color.dark_blue(),
            MoodType.ANGRY: discord.Color.red(),
            MoodType.PLAYFUL: discord.Color.orange(),
            MoodType.EMBARRASSED: discord.Color.pink(),
        }[self]

    @property
    def status_text(self) -> str:
        return {
            MoodType.HAPPY: "😊 Having a great day!",
            MoodType.NEUTRAL: "😐 Roleplay Mode",
            MoodType.SAD: "😢 Feeling down...",
            MoodType.ANGRY: "😡 Don't bother me",
            MoodType.PLAYFUL: "😏 Feeling mischievous",
            MoodType.EMBARRASSED: "😳 Blushing...",
        }[self]

    @property
    def prompt_descriptor(self) -> str:
        """Deskripsi mood untuk inject ke system prompt."""
        return {
            MoodType.HAPPY: (
                "You are currently in a happy mood. "
                "Speak with enthusiasm, use positive words, "
                "and express joy naturally."
            ),
            MoodType.NEUTRAL: (
                "You are in a neutral mood. "
                "Speak normally without strong emotional bias."
            ),
            MoodType.SAD: (
                "You are currently sad. "
                "Speak with melancholy, use shorter sentences, "
                "and express sadness subtly."
            ),
            MoodType.ANGRY: (
                "You are currently angry. "
                "Speak with irritation, use shorter and sharper responses, "
                "and express frustration."
            ),
            MoodType.PLAYFUL: (
                "You are currently playful. "
                "Speak with humor, tease lightly, and be mischievous."
            ),
            MoodType.EMBARRASSED: (
                "You are currently embarrassed. "
                "Speak hesitantly, use stammering or shy expressions, "
                "and show discomfort."
            ),
        }[self]

    @classmethod
    def from_string(cls, value: str) -> Optional["MoodType"]:
        """Parse mood from string. Case-insensitive."""
        mapping = {m.value: m for m in cls}
        return mapping.get(value.lower())


class MoodState:
    """State mood untuk satu channel."""

    def __init__(self, mood: MoodType = MoodType.NEUTRAL):
        self.mood = mood
        self.reason: str = ""

    def set(self, mood: MoodType, reason: str = "") -> None:
        self.mood = mood
        self.reason = reason

    def to_prompt(self) -> str:
        """Return mood descriptor untuk system prompt."""
        return self.mood.prompt_descriptor
