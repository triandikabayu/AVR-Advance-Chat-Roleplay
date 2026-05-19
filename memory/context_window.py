import logging
from typing import Optional

logger = logging.getLogger(__name__)


class SmartContextManager:
    """Smart context window management dengan prioritas bertingkat.

    Priority: System > RAG > Recent > Old Summaries
    Auto-trim berdasarkan model context limit.
    """

    CHARS_PER_TOKEN = 4
    OUTPUT_BUDGET_RATIO = 0.2  # Reserve 20% for model output

    def __init__(self, model_limit: int = 4096):
        self.model_limit = model_limit
        self.input_limit = int(model_limit * (1 - self.OUTPUT_BUDGET_RATIO))

    def assemble(
        self,
        system: str,
        rag_context: str = "",
        recent_messages: list[dict] = None,
        old_summaries: list[str] = None,
    ) -> str:
        """Assemble prompt dengan prioritas bertingkat."""
        recent_messages = recent_messages or []
        old_summaries = old_summaries or []

        parts = [system]
        current_len = self.estimate_tokens(system)

        if rag_context:
            rag_len = self.estimate_tokens(rag_context)
            if current_len + rag_len <= self.input_limit:
                parts.append(rag_context)
                current_len += rag_len
            else:
                remaining = self.input_limit - current_len
                trimmed = self._trim_text(rag_context, remaining)
                if trimmed:
                    parts.append(trimmed)
                    current_len = self.input_limit

        if recent_messages and current_len < self.input_limit:
            recent_text = self._format_messages(recent_messages)
            recent_len = self.estimate_tokens(recent_text)
            if current_len + recent_len <= self.input_limit:
                parts.append(recent_text)
                current_len += recent_len
            else:
                remaining = self.input_limit - current_len
                trimmed = self._trim_text(recent_text, remaining)
                if trimmed:
                    parts.append(trimmed)
                    current_len = self.input_limit

        if old_summaries and current_len < self.input_limit:
            for summary in old_summaries:
                summary_len = self.estimate_tokens(summary)
                if current_len + summary_len <= self.input_limit:
                    parts.append(summary)
                    current_len += summary_len
                else:
                    break

        return "\n\n".join(parts)

    def estimate_tokens(self, text: str) -> int:
        """Estimasi jumlah tokens. Rough: 1 token ≈ 4 chars."""
        if not text:
            return 0
        return len(text) // self.CHARS_PER_TOKEN

    def _format_messages(self, messages: list[dict]) -> str:
        """Format messages menjadi text."""
        lines = []
        for msg in messages:
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            lines.append(f"{role}: {content}")
        return "\n".join(lines)

    def _trim_text(self, text: str, max_tokens: int) -> str:
        """Trim text agar fit dalam max_tokens."""
        max_chars = max_tokens * self.CHARS_PER_TOKEN
        if len(text) <= max_chars:
            return text
        # Trim to word boundary
        trim_at = text.rfind(" ", 0, max_chars)
        if trim_at == -1:
            trim_at = max_chars
        return text[:trim_at] + "\n\n[...truncated to fit context window...]"
