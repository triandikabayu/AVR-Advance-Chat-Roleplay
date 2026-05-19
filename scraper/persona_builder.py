import json
import logging
from typing import Optional

logger = logging.getLogger(__name__)

SYSTEM_PROMPT_TEMPLATE = """
Berdasarkan data karakter di bawah ini, buatlah sebuah system prompt yang komprehensif
untuk AI roleplay. System prompt harus mencakup:

1. **Identitas**: Siapa karakter ini? (nama, asal, umur)
2. **Kepribadian**: Sifat-sifat utama karakter
3. **Gaya bicara**: Cara karakter berbicara (logat, kata favorit, formal/tidak)
4. **Latar belakang**: Sejarah singkat karakter
5. **Hubungan**: Hubungan dengan karakter lain
6. **Tujuan**: Apa yang karakter ini inginkan?

Tulis dalam bahasa Indonesia. Gunakan gaya naratif yang natural.
Jangan gunakan format list — tulis seperti paragraf mengalir.
Panjang: 200-400 kata.
""".strip()

SUMMARY_PROMPT_TEMPLATE = """
Ringkas percakapan berikut menjadi sebuah paragraf singkat (maks 100 kata)
yang menangkap topik utama, keputusan, dan informasi penting.

Percakapan:
{conversation_text}

Ringkasan:
""".strip()


class PersonaBuilder:
    """Menggunakan LLM untuk membangun persona dari data scraped."""

    def __init__(self, lm_client):
        self.lm_client = lm_client

    def build_system_prompt(self, character_name: str, scraped_content: str) -> Optional[str]:
        """Gunakan LLM untuk mengubah data scraped menjadi system prompt persona."""
        messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT_TEMPLATE,
            },
            {
                "role": "user",
                "content": (
                    f"Nama karakter: {character_name}\n\n"
                    f"Data referensi:\n{scraped_content[:6000]}"
                ),
            },
        ]

        prompt = self.lm_client.chat(
            messages,
            temperature=0.5,
            max_tokens=800,
        )

        if prompt is None or not prompt.strip():
            logger.error("LLM failed to generate persona prompt")
            return None

        # Bersihkan jika LLM memberikan pembungkus
        prompt = prompt.strip().strip('"').strip("'")
        logger.info(f"Built system prompt for '{character_name}' ({len(prompt)} chars)")
        return prompt

    @staticmethod
    def build_summary_prompt(conversation_text: str) -> str:
        """Buat prompt untuk meringkas percakapan."""
        return SUMMARY_PROMPT_TEMPLATE.format(
            conversation_text=conversation_text[:4000],
        )

    @staticmethod
    def create_persona_export(
        name: str,
        system_prompt: str,
        description: str,
        source_url: str = "",
        image_paths: Optional[list[str]] = None,
    ) -> str:
        """Export persona ke format JSON."""
        data = {
            "name": name,
            "system_prompt": system_prompt,
            "description": description,
            "source_url": source_url,
            "image_paths": image_paths or [],
            "version": "1.0",
        }
        return json.dumps(data, indent=2, ensure_ascii=False)

    @staticmethod
    def parse_persona_import(json_data: str) -> Optional[dict]:
        """Parse JSON import persona."""
        try:
            data = json.loads(json_data)
            required = ["name", "system_prompt"]
            for field in required:
                if field not in data:
                    logger.error(f"Missing required field: {field}")
                    return None
            return data
        except json.JSONDecodeError as e:
            logger.error(f"Invalid persona JSON: {e}")
            return None
