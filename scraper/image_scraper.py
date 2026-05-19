import logging
import os
from typing import Optional

import requests
from bs4 import BeautifulSoup
from PIL import Image
from io import BytesIO

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "PersonaBot/1.0 (Discord AI Roleplay Bot; "
        "Local educational project)"
    ),
}


class ImageScraper:
    """Scrape gambar karakter dari halaman wiki."""

    def __init__(self, storage_dir: str = "./persona_images"):
        self.storage_dir = storage_dir
        os.makedirs(storage_dir, exist_ok=True)

    def scrape_images(self, url: str, max_images: int = 5) -> list[str]:
        """Scrape URL gambar dari halaman.

        Returns list of image URLs.
        """
        try:
            resp = requests.get(url, headers=HEADERS, timeout=30)
            resp.raise_for_status()
        except requests.RequestException as e:
            logger.error(f"Failed to fetch images from {url}: {e}")
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        image_urls = []

        for img in soup.find_all("img"):
            src = img.get("src") or img.get("data-src") or ""
            if not src:
                continue

            # Filter: hanya gambar yang relevan (ukuran cukup besar)
            if "logo" in src.lower() or "icon" in src.lower():
                continue

            # Pastikan URL absolut
            if src.startswith("//"):
                src = "https:" + src
            elif src.startswith("/"):
                from urllib.parse import urlparse
                parsed = urlparse(url)
                src = f"{parsed.scheme}://{parsed.netloc}{src}"
            elif not src.startswith("http"):
                continue

            # Filter ekstensi
            if any(src.lower().endswith(ext) for ext in [".jpg", ".jpeg", ".png", ".webp", ".gif"]):
                if src not in image_urls:
                    image_urls.append(src)

            if len(image_urls) >= max_images:
                break

        return image_urls

    def download_image(self, image_url: str, persona_name: str, index: int = 0) -> Optional[str]:
        """Download gambar dan simpan ke storage.

        Returns path file atau None.
        """
        safe_name = persona_name.replace(" ", "_").lower()
        ext = self._get_extension(image_url)
        filename = f"{safe_name}_{index}{ext}"
        filepath = os.path.join(self.storage_dir, filename)

        try:
            resp = requests.get(image_url, headers=HEADERS, timeout=15)
            resp.raise_for_status()

            # Validasi ukuran
            if len(resp.content) < 1024:  # Minimal 1KB
                logger.warning(f"Image too small: {image_url}")
                return None

            # Validasi format dengan PIL
            img = Image.open(BytesIO(resp.content))
            img.verify()

            # Simpan
            with open(filepath, "wb") as f:
                f.write(resp.content)

            logger.info(f"Downloaded image: {filepath} ({len(resp.content)} bytes)")
            return filepath

        except Exception as e:
            logger.error(f"Failed to download {image_url}: {e}")
            return None

    @staticmethod
    def _get_extension(url: str) -> str:
        ext = os.path.splitext(url.split("?")[0])[1].lower()
        if ext in [".jpg", ".jpeg", ".png", ".webp", ".gif"]:
            return ext
        return ".jpg"  # default
