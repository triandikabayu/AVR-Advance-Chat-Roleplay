import logging
from typing import Optional

from mood.types import MoodType

logger = logging.getLogger(__name__)

MOOD_DETECTION_PROMPT = """
Based on the conversation below, determine the character's current mood.
Choose ONE from: happy, neutral, sad, angry, playful, embarrassed.

Respond with ONLY the mood name (lowercase), nothing else.
""".strip()


class MoodDetector:
    """Detect mood dari conversation menggunakan LLM."""

    def __init__(self, lm_client):
        self.lm_client = lm_client

    def detect(
        self,
        user_message: str,
        bot_response: str,
        recent_context: Optional[list[dict]] = None,
    ) -> Optional[MoodType]:
        """Detect mood dari percakapan. Return MoodType atau None jika gagal."""
        if self.lm_client is None:
            logger.warning("No LM client for mood detection, defaulting to neutral")
            return MoodType.NEUTRAL

        context_text = ""
        if recent_context:
            parts = []
            for msg in recent_context[-4:]:
                role = msg.get("role", "unknown")
                content = msg.get("content", "")[:200]
                parts.append(f"{role}: {content}")
            context_text = "\n".join(parts)

        messages = [
            {"role": "system", "content": MOOD_DETECTION_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Recent conversation:\n{context_text}\n\n"
                    f"User: {user_message}\n"
                    f"Character response: {bot_response}\n\n"
                    f"What is the character's mood?"
                ),
            },
        ]

        try:
            response = self.lm_client.chat(messages, temperature=0.1, max_tokens=20)
            if response:
                mood = MoodType.from_string(response.strip())
                if mood:
                    logger.debug(f"Mood detected: {mood.value}")
                    return mood
                logger.warning(f"Unknown mood from LLM: {response.strip()}")
        except Exception as e:
            logger.error(f"Mood detection failed: {e}")

        return MoodType.NEUTRAL
