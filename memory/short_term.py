import logging
from collections import deque
from typing import Optional

logger = logging.getLogger(__name__)


class ShortTermMemory:
    """Sliding window buffer untuk menyimpan chat history terbaru.

    Response terakhir otomatis ringkas dan disimpan ke LongTermMemory
    jika buffer penuh (Conversation Summarization).
    """

    def __init__(
        self,
        max_messages: int = 20,
        session_id: str = "default",
        summarize: bool = True,
    ):
        self.max_messages = max_messages
        self.session_id = session_id
        self.summarize = summarize
        self._messages: deque[dict] = deque(maxlen=max_messages)

    def add_message(self, role: str, content: str) -> None:
        """
        Tambah pesan ke buffer.
        role: 'system', 'user', atau 'assistant'
        """
        self._messages.append({"role": role, "content": content})
        logger.debug(f"[{self.session_id}] Added {role} message. Total: {len(self._messages)}")

    def add_user_message(self, content: str) -> None:
        self.add_message("user", content)

    def add_assistant_message(self, content: str) -> None:
        self.add_message("assistant", content)

    def get_context(self) -> list[dict]:
        """Return semua pesan dalam buffer (utk prompt assembly)."""
        return list(self._messages)

    def get_recent(self, n: int) -> list[dict]:
        """Return n pesan terakhir."""
        return list(self._messages)[-n:]

    def clear(self) -> None:
        self._messages.clear()
        logger.info(f"[{self.session_id}] Memory cleared")

    @property
    def count(self) -> int:
        return len(self._messages)

    @property
    def is_full(self) -> bool:
        return len(self._messages) >= self.max_messages

    def set_lm_client(self, lm_client) -> None:
        """Set LM Studio client untuk summarization."""
        self.lm_client = lm_client

    def summarize_response(self, response: str, history: list[dict]) -> tuple[str, Optional[str]]:
        """
        Jika buffer penuh, ringkas response terakhir dan return summary text.
        Return: (summary_text, full_response_or_empty)
        """
        if not self.summarize or not self.is_full:
            return "", response

        last_msg = None
        for msg in reversed(history):
            if msg.get("role") == "assistant":
                last_msg = msg
                break

        if last_msg is None:
            return "", response

        full_response = last_msg["content"]
        summary = ""

        lm = getattr(self, "lm_client", None)
        if lm is not None:
            summary = lm.summarize(full_response, max_chars=100)

        return summary, full_response
