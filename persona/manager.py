import json
import logging
import os
from dataclasses import dataclass
from typing import Optional

from scraper.persona_builder import PersonaBuilder

logger = logging.getLogger(__name__)

DEFAULT_PERSONA_PROMPT = (
    "Kamu adalah asisten AI yang membantu, ramah, dan informatif. "
    "Balaslah dengan bahasa Indonesia yang natural dan santai."
)


@dataclass
class PersonaTweak:
    """Temporary tweak untuk persona."""
    trait: str
    value: str
    intensity: int  # 1-10

    def to_prompt(self) -> str:
        return f"- {self.trait}: {self.value} (intensity: {self.intensity}/10)"


@dataclass
class Scenario:
    """Scenario/story mode untuk persona."""
    setting: str
    situation: str

    def to_prompt(self) -> str:
        return f"Setting: {self.setting}\nSituation: {self.situation}"


class Persona:
    """Representasi satu karakter/persona."""

    def __init__(self, name: str, system_prompt: str, description: str = ""):
        self.name = name
        self.system_prompt = system_prompt
        self.description = description
        self.tweaks: list[PersonaTweak] = []
        self.scenario: Optional[Scenario] = None

    def add_tweak(self, tweak: PersonaTweak) -> None:
        self.tweaks.append(tweak)

    def clear_tweaks(self) -> None:
        self.tweaks.clear()

    def set_scenario(self, scenario: Scenario) -> None:
        self.scenario = scenario

    def clear_scenario(self) -> None:
        self.scenario = None

    def get_full_system_prompt(self) -> str:
        """Return system prompt dengan tweaks dan scenario."""
        parts = [self.system_prompt]

        if self.tweaks:
            tweak_lines = "\n".join(t.to_prompt() for t in self.tweaks)
            parts.append(f"\n[Current Tweaks]\n{tweak_lines}")

        if self.scenario:
            parts.append(f"\n[Current Scenario]\n{self.scenario.to_prompt()}")

        return "\n\n".join(parts)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "system_prompt": self.system_prompt,
            "description": self.description,
        }


class PersonaManager:
    """Manajemen persona — in-memory + export/import."""

    def __init__(self, default_name: str = "Assistant"):
        self._personas: dict[str, Persona] = {}
        self._active: Optional[str] = None
        self._builder: Optional[PersonaBuilder] = None

        # Create default persona
        self.create_persona(
            name=default_name,
            system_prompt=DEFAULT_PERSONA_PROMPT,
            description="Default assistant persona",
        )

    def set_builder(self, lm_client, images_dir: str = "./persona_images"):
        """Set persona builder untuk build persona dari scraped data."""
        self._builder = PersonaBuilder(lm_client)
        os.makedirs(images_dir, exist_ok=True)

        # Auto-create default persona if not exists
        if "Assistant" not in self._personas:
            self.create_persona(
                name="Assistant",
                system_prompt=DEFAULT_PERSONA_PROMPT,
                description="Default assistant persona",
            )

    def create_persona(self, name: str, system_prompt: str, description: str = "") -> Persona:
        persona = Persona(name=name, system_prompt=system_prompt, description=description)
        self._personas[name] = persona
        if self._active is None:
            self._active = name
        logger.info(f"Persona '{name}' created")
        return persona

    def set_active(self, name: str) -> bool:
        if name not in self._personas:
            logger.warning(f"Persona '{name}' not found")
            return False
        self._active = name
        logger.info(f"Active persona switched to '{name}'")
        return True

    def get_active(self) -> Optional[Persona]:
        if self._active is None:
            return None
        return self._personas.get(self._active)

    def get(self, name: str) -> Optional[Persona]:
        return self._personas.get(name)

    def list_personas(self) -> list[Persona]:
        return list(self._personas.values())

    def delete_persona(self, name: str) -> bool:
        if name not in self._personas:
            return False
        # Don't allow deleting the last persona
        if len(self._personas) <= 1:
            return False
        del self._personas[name]
        if self._active == name:
            self._active = next(iter(self._personas.keys()))
        logger.info(f"Persona '{name}' deleted")
        return True

    def build_persona_from_data(
        self,
        character_name: str,
        scraped_content: str,
        source_url: str = "",
        image_paths: Optional[list[str]] = None,
    ) -> Optional[Persona]:
        """Build persona dari data scraped menggunakan LLM."""
        if not self._builder:
            logger.warning("No persona builder set. Create persona manually instead.")
            return None

        # Build system prompt
        system_prompt = self._builder.build_system_prompt(character_name, scraped_content)
        if system_prompt is None:
            logger.error("Failed to build persona from data")
            return None

        # Create persona
        persona = self.create_persona(
            name=character_name,
            system_prompt=system_prompt,
            description=character_name[:50],
        )

        # Save image paths to persona
        if image_paths:
            persona.description = (
                f"{persona.description}\n\nImages: {', '.join(image_paths)}"
            )

        logger.info(f"Built persona '{character_name}' from scraped data")
        return persona

    def export_persona(self, name: str) -> Optional[str]:
        """Export persona ke JSON string."""
        persona = self.get(name)
        if persona is None:
            return None
        return PersonaBuilder.create_persona_export(
            name=persona.name,
            system_prompt=persona.system_prompt,
            description=persona.description,
        )

    def import_persona(self, json_string: str) -> Optional[Persona]:
        """Import persona dari JSON string."""
        data = PersonaBuilder.parse_persona_import(json_string)
        if data is None:
            return None

        name = data.get("name")
        system_prompt = data.get("system_prompt")
        description = data.get("description", "")
        image_paths = data.get("image_paths", [])

        persona = self.create_persona(name, system_prompt, description)

        if image_paths:
            persona.description += f"\n\nImages: {', '.join(image_paths)}"

        logger.info(f"Imported persona '{name}'")
        return persona

    def apply_tweak(self, name: str, trait: str, value: str, intensity: int) -> bool:
        """Apply tweak ke persona. Return False jika persona tidak ditemukan."""
        persona = self.get(name)
        if persona is None:
            return False
        persona.add_tweak(PersonaTweak(trait=trait, value=value, intensity=intensity))
        logger.info(f"Tweak applied to '{name}': {trait}={value} ({intensity}/10)")
        return True

    def clear_tweaks(self, name: str) -> bool:
        """Clear semua tweak dari persona."""
        persona = self.get(name)
        if persona is None:
            return False
        persona.clear_tweaks()
        logger.info(f"Tweaks cleared for '{name}'")
        return True

    def set_scenario(self, name: str, setting: str, situation: str) -> bool:
        """Set scenario untuk persona."""
        persona = self.get(name)
        if persona is None:
            return False
        persona.set_scenario(Scenario(setting=setting, situation=situation))
        logger.info(f"Scenario set for '{name}': {setting}")
        return True

    def clear_scenario(self, name: str) -> bool:
        """Clear scenario dari persona."""
        persona = self.get(name)
        if persona is None:
            return False
        persona.clear_scenario()
        logger.info(f"Scenario cleared for '{name}'")
        return True

    def list_exportable(self) -> list[dict]:
        """Returns list of exportable personas with JSON string."""
        result = []
        for p in self.list_personas():
            json_str = self.export_persona(p.name)
            if json_str is not None:
                result.append({"name": p.name, "json": json_str})
        return result
