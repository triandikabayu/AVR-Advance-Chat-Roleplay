import logging
import time
from typing import Optional

from openai import OpenAI, APIError, Timeout

logger = logging.getLogger(__name__)


class LMStudioClient:
    """Client untuk menghubungi LM Studio local server via OpenAI-compatible API."""

    def __init__(
        self,
        base_url: str,
        model: str = "",
        summary_model: str = "",
        timeout: int = 60,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.summary_model = summary_model
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._client: Optional[OpenAI] = None

    def _get_client(self) -> OpenAI:
        if self._client is None:
            self._client = OpenAI(
                base_url=f"{self.base_url}/v1",
                api_key="not-needed",  # LM Studio doesn't require API key
            )
        return self._client

    def summarize(
        self,
        text: str,
        max_chars: int = 1000,
    ) -> Optional[str]:
        """Ringkas teks panjang menjadi paragraf singkat."""
        if len(text) <= max_chars:
            return text

        messages = [
            {
                "role": "system",
                "content": (
                    "Kamu adalah ringkasan teks yang ringkas dan padat. "
                    "Ringkas teks di bawah ini menjadi paling banyak 100 kata. "
                    "Jangan gunakan format list — tulis sebagai paragraf mengalir."
                ),
            },
            {
                "role": "user",
                "content": f"Ringkas ini: {text[:3500]}",
            },
        ]

        response = self.chat(messages, max_tokens=max_chars)
        if response is None:
            return None

        return response.strip()

    def chat(
        self,
        messages: list[dict],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> Optional[str]:
        """
        Kirim chat messages ke LM Studio dan return response text.
        Returns None jika gagal.
        """
        client = self._get_client()
        kwargs = {
            "messages": messages,
            "temperature": temperature if temperature is not None else self.temperature,
            "max_tokens": max_tokens if max_tokens is not None else self.max_tokens,
            "timeout": self.timeout,
        }
        if self.model:
            kwargs["model"] = self.model

        try:
            start = time.time()
            response = client.chat.completions.create(**kwargs)
            elapsed = time.time() - start
            logger.info(f"LM Studio responded in {elapsed:.2f}s")

            content = response.choices[0].message.content
            return content

        except Timeout:
            logger.error(f"LM Studio request timeout after {self.timeout}s")
            return None
        except APIError as e:
            logger.error(f"LM Studio API error: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected LM Studio error: {e}")
            return None

    def get_model_context_limit(self) -> int:
        """Dapatkan context limit dari model di LM Studio.
        
        Returns context length dalam tokens. Fallback ke 4096.
        """
        try:
            client = self._get_client()
            models = client.models.list()
            if models.data:
                model = models.data[0]
                if hasattr(model, 'context_length'):
                    return model.context_length
                if hasattr(model, 'extra') and model.extra:
                    ctx = model.extra.get("context_length") or model.extra.get("max_tokens")
                    if ctx:
                        return int(ctx)
        except Exception as e:
            logger.warning(f"Failed to get model context limit: {e}")
        
        return 4096

    def health_check(self) -> bool:
        """Cek apakah LM Studio server reachable."""
        try:
            client = self._get_client()
            client.models.list()
            return True
        except Exception as e:
            logger.warning(f"LM Studio health check failed: {e}")
            return False
