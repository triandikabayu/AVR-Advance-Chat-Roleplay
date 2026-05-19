import logging
from typing import Optional

logger = logging.getLogger(__name__)


class MultiAgentSession:
    """Manage multi-agent conversation session."""

    def __init__(
        self,
        channel_id: int,
        personas: list,
        max_turns: int = 10,
    ):
        self.channel_id = channel_id
        self.personas = personas
        self.active = True
        self.turn_index = 0
        self.max_turns = max_turns
        self.turn_count = 0

    def get_current_persona(self):
        """Return persona yang giliran berikutnya."""
        return self.personas[self.turn_index]

    def advance_turn(self) -> None:
        """Pindah ke persona berikutnya."""
        self.turn_index = (self.turn_index + 1) % len(self.personas)
        self.turn_count += 1

    def is_active(self) -> bool:
        """Cek apakah session masih aktif."""
        return self.active and self.turn_count < self.max_turns

    def stop(self) -> None:
        """Hentikan session."""
        self.active = False
        logger.info(f"Multi-agent session stopped for channel {self.channel_id}")

    def status_text(self) -> str:
        """Return status text untuk display."""
        current = self.get_current_persona()
        return (
            f"Turn {self.turn_count + 1}/{self.max_turns} | "
            f"Current: **{current.name}** | "
            f"Personas: {', '.join(p.name for p in self.personas)}"
        )
