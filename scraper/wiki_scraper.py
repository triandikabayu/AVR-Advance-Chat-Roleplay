import logging
import re
from typing import Optional

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# User-Agent untuk request
HEADERS = {
    "User-Agent": (
        "PersonaBot/1.0 (Discord AI Roleplay Bot; "
        "Local educational project)"
    ),
}


class WikiScraper:
    """Scrape data karakter dari wiki/internet."""

    @staticmethod
    def _is_url(text: str) -> bool:
        return text.startswith("http://") or text.startswith("https://")

    @staticmethod
    def _build_fandom_url(name: str) -> str:
        """Coba tebak URL Fandom untuk nama karakter."""
        # Format: https://{fandom}.fandom.com/wiki/{Character_Name}
        # Contoh sederhana: asumsi wikipedia indonesia
        safe_name = name.strip().replace(" ", "_")
        return f"https://en.wikipedia.org/wiki/{safe_name}"

    def scrape_url(self, url: str) -> Optional[str]:
        """Scrape teks dari URL. Return konten utama atau None."""
        try:
            resp = requests.get(url, headers=HEADERS, timeout=30)
            resp.raise_for_status()
        except requests.RequestException as e:
            logger.error(f"Failed to fetch {url}: {e}")
            return None

        soup = BeautifulSoup(resp.text, "html.parser")

        # Hapus elemen yang tidak diinginkan
        for tag in soup.find_all(["script", "style", "nav", "footer", "aside"]):
            tag.decompose()

        # Coba ambil konten utama
        content = ""

        # Fandom / Wikipedia specific
        main_content = (
            soup.find("div", class_="mw-parser-output")
            or soup.find("div", class_="page-content")
            or soup.find("article")
            or soup.find("main")
            or soup.find("body")
        )

        if main_content:
            # Ambil heading dan paragraf
            for element in main_content.find_all(["h1", "h2", "h3", "h4", "p", "li"]):
                text = element.get_text(strip=True)
                if text and len(text) > 10:
                    # Skip navigational text
                    if any(
                        keyword in text.lower()
                        for keyword in ["edit", "edit source", "references", "external links"]
                    ):
                        continue
                    tag = element.name
                    if tag.startswith("h"):
                        content += f"\n### {text}\n"
                    else:
                        content += f"{text}\n"

        # Fallback: ambil semua teks
        if not content:
            content = soup.get_text(separator="\n", strip=True)

        # Bersihkan whitespace
        lines = [line.strip() for line in content.split("\n") if line.strip()]
        content = "\n".join(lines)

        # Batasi panjang (max ~8000 karakter)
        max_chars = 8000
        if len(content) > max_chars:
            content = content[:max_chars] + "\n\n[...content truncated...]"

        logger.info(f"Scraped {len(content)} chars from {url}")
        return content

    def scrape(self, query: str) -> Optional[dict]:
        """Scrape data dari nama karakter atau URL.

        Returns dict: {source_url, content} atau None.
        """
        if self._is_url(query):
            url = query
        else:
            # Coba Wikipedia dulu (yang paling reliable)
            url = self._build_fandom_url(query)

        content = self.scrape_url(url)
        if content is None:
            return None

        return {
            "source_url": url,
            "content": content,
            "raw_query": query,
        }
