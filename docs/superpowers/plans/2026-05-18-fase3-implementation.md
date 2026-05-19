# Fase 3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement 7 new features for PersonaBot: Dynamic Mood & Status, Multi-Agent Group Chat, Proactive Messaging, Smart Context Window, Runtime Persona Tweaks, User Relationship Tracking, and Scenario/Story Mode.

**Architecture:** All features are local-first (LM Studio + SQLite), inject context into system prompts, and follow existing module patterns (cogs for bot, separate packages for mood/memory).

**Tech Stack:** Python 3.12, discord.py, openai (LM Studio compatible), chromadb, sqlite3 (built-in), pytest.

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `mood/__init__.py` | Create | Package init, exports |
| `mood/types.py` | Create | MoodType enum, MoodState, color/emoji mapping |
| `mood/detector.py` | Create | LLM-based mood detection |
| `bot/multi_agent.py` | Create | MultiAgentSession manager |
| `bot/proactive.py` | Create | ProactiveMessageScheduler |
| `memory/context_window.py` | Create | SmartContextManager |
| `memory/relationships.py` | Create | RelationshipManager (SQLite) |
| `bot/client.py` | Modify | +mood_store, +multi_agent_sessions, +track_user_activity |
| `bot/commands.py` | Modify | +11 new commands |
| `bot/events.py` | Modify | +mood detection, +multi-agent routing, +relationship tracking |
| `llm/lm_studio.py` | Modify | +get_model_context_limit() |
| `persona/manager.py` | Modify | +tweaks, +scenarios |
| `config/settings.py` | Modify | +new env vars |
| `main.py` | Modify | +start proactive scheduler |
| `.env.example` | Modify | +new env vars documentation |
| `tests/test_mood.py` | Create | Mood system tests |
| `tests/test_multi_agent.py` | Create | Multi-agent tests |
| `tests/test_context_window.py` | Create | Context window tests |
| `tests/test_persona_tweaks.py` | Create | Persona tweaks + scenario tests |
| `tests/test_relationships.py` | Create | Relationship tracking tests |
| `tests/test_proactive.py` | Create | Proactive messaging tests |

---

### Task 1: Mood System Foundation

**Files:**
- Create: `mood/__init__.py`
- Create: `mood/types.py`
- Create: `mood/detector.py`
- Test: `tests/test_mood.py`

- [ ] **Step 1: Create `mood/__init__.py`**

```python
from mood.types import MoodType, MoodState
from mood.detector import MoodDetector

__all__ = ["MoodType", "MoodState", "MoodDetector"]
```

- [ ] **Step 2: Create `mood/types.py`**

```python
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
```

- [ ] **Step 3: Create `mood/detector.py`**

```python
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
        recent_context: list[dict] = None,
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
```

Note: The `chat` method on LMStudioClient accepts `temperature` and `max_tokens` as kwargs via the `**kwargs` mechanism. But looking at the current implementation, `chat` does NOT accept `**kwargs`. It uses hardcoded `self.temperature` and `self.max_tokens`. So we need to update `lm_studio.py` to accept optional overrides. This will be done in Task 4. For now, the detector will use the default temperature/max_tokens.

Actually, let me fix this now — the detector needs to pass temperature=0.1 and max_tokens=20 for mood detection. I'll update the `chat` method signature in Task 1 since it's a dependency.

- [ ] **Step 3b: Update `llm/lm_studio.py` — add optional kwargs to `chat`**

Change the `chat` method to accept optional `temperature` and `max_tokens` overrides:

Replace the entire `chat` method:

```python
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
```

Also add `from typing import Optional` at the top if not already present (it is).

- [ ] **Step 4: Create `tests/test_mood.py`**

```python
import pytest
from unittest.mock import MagicMock

from mood.types import MoodType, MoodState
from mood.detector import MoodDetector


class TestMoodType:
    def test_emoji_mapping(self):
        assert MoodType.HAPPY.emoji == "😊"
        assert MoodType.NEUTRAL.emoji == "😐"
        assert MoodType.SAD.emoji == "😢"
        assert MoodType.ANGRY.emoji == "😡"
        assert MoodType.PLAYFUL.emoji == "😏"
        assert MoodType.EMBARRASSED.emoji == "😳"

    def test_prompt_descriptor_not_empty(self):
        for mood in MoodType:
            desc = mood.prompt_descriptor
            assert len(desc) > 10
            assert "You are" in desc

    def test_from_string_valid(self):
        assert MoodType.from_string("happy") == MoodType.HAPPY
        assert MoodType.from_string("HAPPY") == MoodType.HAPPY
        assert MoodType.from_string("neutral") == MoodType.NEUTRAL
        assert MoodType.from_string("angry") == MoodType.ANGRY

    def test_from_string_invalid(self):
        assert MoodType.from_string("unknown") is None
        assert MoodType.from_string("") is None

    def test_status_text(self):
        assert "😊" in MoodType.HAPPY.status_text
        assert "😐" in MoodType.NEUTRAL.status_text


class TestMoodState:
    def test_default_is_neutral(self):
        state = MoodState()
        assert state.mood == MoodType.NEUTRAL

    def test_set_mood(self):
        state = MoodState()
        state.set(MoodType.HAPPY, "user said something funny")
        assert state.mood == MoodType.HAPPY
        assert "funny" in state.reason

    def test_to_prompt(self):
        state = MoodState(MoodType.ANGRY)
        prompt = state.to_prompt()
        assert "angry" in prompt.lower()


class TestMoodDetector:
    def test_detect_with_none_client(self):
        detector = MoodDetector(lm_client=None)
        result = detector.detect("hello", "hi there")
        assert result == MoodType.NEUTRAL

    def test_detect_with_mock_client(self):
        mock_client = MagicMock()
        mock_client.chat.return_value = "happy"
        detector = MoodDetector(lm_client=mock_client)

        result = detector.detect("Let's go party!", "Yay! I love parties!")
        assert result == MoodType.HAPPY

    def test_detect_with_mock_client_invalid_response(self):
        mock_client = MagicMock()
        mock_client.chat.return_value = "super_duper_happy"
        detector = MoodDetector(lm_client=mock_client)

        result = detector.detect("test", "response")
        assert result == MoodType.NEUTRAL

    def test_detect_with_context(self):
        mock_client = MagicMock()
        mock_client.chat.return_value = "playful"
        detector = MoodDetector(lm_client=mock_client)

        context = [
            {"role": "user", "content": "Hey!"},
            {"role": "assistant", "content": "What's up?"},
        ]
        result = detector.detect("Wanna play a game?", "Sure! I'm game!")
        assert result == MoodType.PLAYFUL
```

- [ ] **Step 5: Run tests**

Run: `cd C:\Coding\project\discord-chatbot && python -m pytest tests/test_mood.py -v`
Expected: All tests pass

- [ ] **Step 6: Commit**

```bash
git add mood/ tests/test_mood.py llm/lm_studio.py
git commit -m "feat(fase3): add mood system foundation (types, detector, tests)"
```

---

### Task 2: Mood Integration

**Files:**
- Modify: `bot/client.py` — add mood_store, update_activity_status method
- Modify: `bot/events.py` — integrate mood detection + prompt injection + embed color
- Modify: `bot/commands.py` — add `/mood set`, `/mood status` commands

- [ ] **Step 1: Update `bot/client.py`**

Replace the entire file:

```python
import logging

import discord
from discord.ext import commands

from config.settings import Settings
from mood.types import MoodType, MoodState

logger = logging.getLogger(__name__)


class PersonaBot(commands.Bot):
    """Custom Discord bot dengan state untuk PersonaBot."""

    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True

        super().__init__(
            command_prefix="!",
            intents=intents,
            activity=discord.Activity(
                type=discord.ActivityType.playing,
                name="Roleplay Mode 🎭",
            ),
        )

        # Akan di-set dari main.py setelah inisialisasi
        self.lm_client = None
        self.ltm_client = None  # Long-term memory client
        self.persona_manager = None
        self.memory_store: dict[int, object] = {}  # channel_id -> ShortTermMemory

        # Fase 3: Mood state per channel
        self.mood_store: dict[int, MoodState] = {}

    def get_mood(self, channel_id: int) -> MoodState:
        """Get or create mood state for channel."""
        if channel_id not in self.mood_store:
            self.mood_store[channel_id] = MoodState()
        return self.mood_store[channel_id]

    async def update_activity_status(self, mood: MoodType) -> None:
        """Update Discord activity status berdasarkan mood."""
        activity = discord.Activity(
            type=discord.ActivityType.playing,
            name=mood.status_text,
        )
        await self.change_presence(activity=activity)

    async def setup_hook(self):
        """Load cogs setelah bot siap."""
        await self.load_extension("bot.commands")
        await self.load_extension("bot.events")
        logger.info("Cogs loaded")

    async def on_ready(self):
        logger.info(f"Bot logged in as {self.user} (ID: {self.user.id})")
        await self.tree.sync()
        logger.info("Slash commands synced")
```

- [ ] **Step 2: Update `bot/commands.py` — add mood commands**

Add these commands to the Commands cog, before the `# STATUS & HELP` section. Insert after the `# MEMORY COMMANDS` section (after `memory_clear` command, before `status` command):

```python
    # ──────────────────────────────────────────────────────────────────
    # MOOD COMMANDS
    # ──────────────────────────────────────────────────────────────────

    @app_commands.command(name="mood", description="Set atau lihat mood persona")
    @app_commands.describe(
        action="Action: 'set' atau 'status'",
        mood="Nama mood (happy, neutral, sad, angry, playful, embarrassed)",
    )
    @app_commands.choices(
        mood=[
            app_commands.Choice(name="😊 Happy", value="happy"),
            app_commands.Choice(name="😐 Neutral", value="neutral"),
            app_commands.Choice(name="😢 Sad", value="sad"),
            app_commands.Choice(name="😡 Angry", value="angry"),
            app_commands.Choice(name="😏 Playful", value="playful"),
            app_commands.Choice(name="😳 Embarrassed", value="embarrassed"),
        ]
    )
    async def mood(self, interaction: discord.Interaction, action: str, mood: str = "neutral"):
        from mood.types import MoodType

        bot = self.bot
        channel_id = interaction.channel_id
        mood_state = bot.get_mood(channel_id)

        if action.lower() == "set":
            mood_type = MoodType.from_string(mood)
            if mood_type is None:
                await interaction.response.send_message(
                    f"❌ Mood '{mood}' tidak valid. Pilih: happy, neutral, sad, angry, playful, embarrassed",
                    ephemeral=True,
                )
                return

            mood_state.set(mood_type, "Set manually by user")

            # Update Discord status
            try:
                await bot.update_activity_status(mood_type)
            except Exception as e:
                logger.warning(f"Failed to update activity status: {e}")

            embed = discord.Embed(
                title=f"{mood_type.emoji} Mood Changed",
                description=f"Persona sekarang dalam mood **{mood_type.value}**",
                color=mood_type.discord_color,
            )
            await interaction.response.send_message(embed=embed)

        elif action.lower() == "status":
            embed = discord.Embed(
                title=f"{mood_state.mood.emoji} Current Mood",
                description=f"Mood: **{mood_state.mood.value}**\nReason: {mood_state.reason or 'Auto-detected'}",
                color=mood_state.mood.discord_color,
            )
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message(
                "❌ Action tidak valid. Gunakan 'set' atau 'status'.",
                ephemeral=True,
            )
```

- [ ] **Step 3: Update `bot/events.py` — integrate mood**

Replace the entire `_handle_chat` method. The full file becomes:

```python
import logging

import discord
from discord.ext import commands

from memory.short_term import ShortTermMemory
from config.settings import Settings
from mood.detector import MoodDetector
from memory.relationships import RelationshipType

logger = logging.getLogger(__name__)


class Events(commands.Cog):
    """Event handlers untuk bot."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._mood_detector: MoodDetector | None = None
        self._relationship_manager = None

    def _get_mood_detector(self) -> MoodDetector:
        if self._mood_detector is None:
            self._mood_detector = MoodDetector(self.bot.lm_client)
        return self._mood_detector

    def _get_relationship_manager(self):
        if self._relationship_manager is None:
            from memory.relationships import RelationshipManager
            self._relationship_manager = RelationshipManager()
        return self._relationship_manager

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return

        if message.content.startswith("/") or message.content.startswith("!"):
            return

        # Check multi-agent session first (Task 3)
        channel_id = message.channel.id
        session = getattr(self.bot, "multi_agent_sessions", {}).get(channel_id)
        if session and session.is_active():
            await self._handle_multi_agent(message, session)
            return

        if not isinstance(message.channel, discord.DMChannel):
            return

        await self._handle_chat(message)

    async def _handle_chat(self, message: discord.Message):
        """Handle chat via DM dengan mood, RAG, relationship, dan long-term memory."""
        bot = self.bot

        if bot.lm_client is None:
            await message.reply("❌ LM Studio belum dikonfigurasi.")
            return

        if bot.ltm_client is None:
            logger.warning("ChromaDB tidak terkonfigurasi untuk sesi ini")

        channel_id = message.channel.id
        if channel_id not in bot.memory_store:
            mem = ShortTermMemory(
                max_messages=Settings.MAX_SHORT_TERM_MESSAGES,
                session_id=str(channel_id),
                summarize=True,
            )
            mem.set_lm_client(bot.lm_client)
            bot.memory_store[channel_id] = mem

        memory = bot.memory_store[channel_id]

        persona = bot.persona_manager.get_active()
        if persona is None:
            await message.reply("❌ Tidak ada persona aktif.")
            return

        # ── Relationship ──
        user_id = str(message.author.id)
        username = message.author.display_name
        rel_manager = self._get_relationship_manager()
        rel = rel_manager.get_or_create(user_id, username)
        rel_manager.increment_interaction(user_id)
        rel_prompt = RelationshipType.prompt_descriptor(rel.relationship_type, username)

        # ── RAG ──
        rag_context = ""
        if bot.ltm_client is not None:
            try:
                rag_results = bot.ltm_client.query_memories(
                    channel_id=channel_id,
                    query=message.content,
                    n_results=3,
                )
                if rag_results:
                    rag_parts = []
                    for item in rag_results:
                        rag_parts.append(f"- {item['document'][:200]}")
                    rag_context = "\n".join(rag_parts)
                    logger.debug(f"[{channel_id}] Found {len(rag_results)} relevant memories")
            except Exception as e:
                logger.warning(f"RAG query failed: {e}")

        # ── Mood ──
        mood_state = bot.get_mood(channel_id)
        mood_prompt = mood_state.to_prompt()

        async with message.channel.typing():
            system_content = f"{persona.system_prompt}\n\n{mood_prompt}\n\n{rel_prompt}{rag_context}"
            messages = [{"role": "system", "content": system_content}]
            messages.extend(memory.get_context())
            messages.append({"role": "user", "content": message.content})

            response = bot.lm_client.chat(messages)

            if response is None:
                await message.reply(
                    "❌ Gagal mendapatkan response dari LM Studio. "
                    f"Pastikan LM Studio sedang berjalan di `{bot.lm_client.base_url}`."
                )
                return

            memory.add_user_message(message.content)
            memory.add_assistant_message(response)

            # Auto-detect mood dari response
            try:
                detector = self._get_mood_detector()
                new_mood = detector.detect(
                    user_message=message.content,
                    bot_response=response,
                    recent_context=memory.get_context()[-4:],
                )
                if new_mood and new_mood != mood_state.mood:
                    mood_state.set(new_mood, "Auto-detected from conversation")
                    try:
                        await bot.update_activity_status(new_mood)
                    except Exception as e:
                        logger.warning(f"Failed to update activity status: {e}")
            except Exception as e:
                logger.warning(f"Mood detection failed: {e}")

            if len(response) > 1900:
                response = response[:1900] + "..."

            embed = discord.Embed(
                title=f"{mood_state.mood.emoji} {persona.name}",
                description=response,
                color=mood_state.mood.discord_color,
            )
            embed.set_footer(text=f"Mood: {mood_state.mood.value} | Memory: {memory.count} pesan")
            await message.reply(embed=embed)

            # ── Relationship Auto-Detect ──
            if rel.interaction_count > 2 and bot.lm_client:
                try:
                    from memory.relationships import RELATIONSHIP_DETECTION_PROMPT
                    detect_messages = [
                        {"role": "system", "content": RELATIONSHIP_DETECTION_PROMPT},
                        {"role": "user", "content": f"User: {message.content}\nCharacter: {response}"},
                    ]
                    detected = bot.lm_client.chat(detect_messages, temperature=0.1, max_tokens=20)
                    if detected:
                        new_rel = RelationshipType.from_string(detected.strip())
                        if new_rel and new_rel != rel.relationship_type:
                            rel_manager.update_relationship(user_id, new_rel, "Auto-detected")
                except Exception as e:
                    logger.warning(f"Relationship detection failed: {e}")

            # ── Summarization ──
            if memory.is_full and bot.ltm_client is not None:
                try:
                    summary, full_response = memory.summarize_response(
                        response, memory.get_context()
                    )
                    if summary:
                        bot.ltm_client.store_summary(
                            channel_id=channel_id,
                            summary_text=summary,
                            message_count=len(memory.get_context()),
                            metadata={"persona": persona.name},
                        )
                        logger.info(
                            f"[{channel_id}] Stored summary ({len(summary)} chars) "
                            f"for {len(memory.get_context())} messages"
                        )
                except Exception as e:
                    logger.error(f"Failed to store memory summary: {e}")


async def setup(bot: commands.Bot):
    await bot.add_cog(Events(bot))
    logger.info("Events cog loaded")
```

Note: The `_handle_multi_agent` method will be added in Task 3.

- [ ] **Step 4: Run tests**

Run: `cd C:\Coding\project\discord-chatbot && python -m pytest tests/test_mood.py -v`
Expected: All tests pass (existing mood tests still pass)

Also verify imports: `python -c "from bot.events import Events; from bot.commands import Commands; print('OK')"`

- [ ] **Step 5: Commit**

```bash
git add bot/client.py bot/events.py bot/commands.py
git commit -m "feat(fase3): integrate mood into bot events and commands"
```

---

### Task 3: Multi-Agent Group Chat

**Files:**
- Create: `bot/multi_agent.py`
- Modify: `bot/events.py` — add multi-agent routing
- Modify: `bot/commands.py` — add `/multi_agent` commands
- Test: `tests/test_multi_agent.py`

- [ ] **Step 1: Write test `tests/test_multi_agent.py`**

```python
import pytest
from unittest.mock import MagicMock

from bot.multi_agent import MultiAgentSession


class FakePersona:
    def __init__(self, name, prompt):
        self.name = name
        self.system_prompt = prompt


class TestMultiAgentSession:
    def test_create_session(self):
        p1 = FakePersona("Naruto", "Naruto prompt")
        p2 = FakePersona("Sasuke", "Sasuke prompt")
        session = MultiAgentSession(channel_id=123, personas=[p1, p2])

        assert session.channel_id == 123
        assert len(session.personas) == 2
        assert session.active is True
        assert session.turn_index == 0
        assert session.max_turns == 10
        assert session.turn_count == 0

    def test_get_current_persona(self):
        p1 = FakePersona("Naruto", "Naruto prompt")
        p2 = FakePersona("Sasuke", "Sasuke prompt")
        session = MultiAgentSession(channel_id=123, personas=[p1, p2])

        assert session.get_current_persona().name == "Naruto"
        session.advance_turn()
        assert session.get_current_persona().name == "Sasuke"

    def test_advance_turn(self):
        p1 = FakePersona("A", "A")
        p2 = FakePersona("B", "B")
        session = MultiAgentSession(channel_id=123, personas=[p1, p2])

        session.advance_turn()
        assert session.turn_index == 1
        assert session.turn_count == 1

        session.advance_turn()
        assert session.turn_index == 0
        assert session.turn_count == 2

    def test_max_turns_reached(self):
        p1 = FakePersona("A", "A")
        p2 = FakePersona("B", "B")
        session = MultiAgentSession(channel_id=123, personas=[p1, p2], max_turns=2)

        session.advance_turn()
        assert session.is_active()  # turn_count=1 < max=2

        session.advance_turn()
        assert not session.is_active()  # turn_count=2 == max=2

    def test_stop_session(self):
        p1 = FakePersona("A", "A")
        session = MultiAgentSession(channel_id=123, personas=[p1])
        session.stop()
        assert session.active is False

    def test_is_active(self):
        p1 = FakePersona("A", "A")
        session = MultiAgentSession(channel_id=123, personas=[p1], max_turns=1)
        assert session.is_active()
        session.advance_turn()
        assert not session.is_active()
        session.stop()
        assert not session.is_active()
```

- [ ] **Step 2: Create `bot/multi_agent.py`**

```python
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
```

- [ ] **Step 3: Update `bot/events.py` — add multi-agent routing**

Add the multi-agent check at the top of `on_message`, before the DM-only check. The `on_message` method becomes:

```python
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return

        if message.content.startswith("/") or message.content.startswith("!"):
            return

        # Check multi-agent session first
        channel_id = message.channel.id
        session = getattr(self.bot, "multi_agent_sessions", {}).get(channel_id)
        if session and session.is_active():
            await self._handle_multi_agent(message, session)
            return

        # Proses hanya di DM (jika bukan multi-agent)
        if not isinstance(message.channel, discord.DMChannel):
            return

        await self._handle_chat(message)
```

Add the `_handle_multi_agent` method to the Events class (after `_handle_chat`):

```python
    async def _handle_multi_agent(self, message: discord.Message, session):
        """Handle multi-agent conversation."""
        bot = self.bot

        if bot.lm_client is None:
            await message.reply("❌ LM Studio belum dikonfigurasi.")
            session.stop()
            return

        channel_id = message.channel.id
        if channel_id not in bot.memory_store:
            mem = ShortTermMemory(
                max_messages=Settings.MAX_SHORT_TERM_MESSAGES,
                session_id=f"multi_{channel_id}",
                summarize=True,
            )
            mem.set_lm_client(bot.lm_client)
            bot.memory_store[channel_id] = mem

        memory = bot.memory_store[channel_id]
        persona = session.get_current_persona()

        mood_state = bot.get_mood(channel_id)
        mood_prompt = mood_state.to_prompt()

        async with message.channel.typing():
            system_content = f"{persona.system_prompt}\n\n{mood_prompt}"
            messages = [{"role": "system", "content": system_content}]
            messages.extend(memory.get_context())
            messages.append({"role": "user", "content": message.content})

            response = bot.lm_client.chat(messages)

            if response is None:
                await message.reply(
                    f"❌ {persona.name} gagal merespons. Session dihentikan."
                )
                session.stop()
                return

            memory.add_user_message(message.content)
            memory.add_assistant_message(f"[{persona.name}] {response}")

            if len(response) > 1900:
                response = response[:1900] + "..."

            embed = discord.Embed(
                title=f"{mood_state.mood.emoji} {persona.name}",
                description=response,
                color=mood_state.mood.discord_color,
            )
            embed.set_footer(text=f"Multi-Agent | {session.status_text()}")
            await message.channel.send(embed=embed)

            session.advance_turn()

            if not session.is_active():
                await message.channel.send(
                    f"🏁 Multi-agent session selesai! "
                    f"Total {session.turn_count} turns. "
                    f"Gunakan `/multi_agent start` untuk mulai lagi."
                )
                session.stop()
```

- [ ] **Step 4: Update `bot/client.py` — add multi_agent_sessions**

Add to `__init__`:
```python
        # Fase 3: Multi-agent sessions
        self.multi_agent_sessions: dict[int, object] = {}  # channel_id -> MultiAgentSession
```

- [ ] **Step 5: Add `/multi_agent` commands to `bot/commands.py`**

Add before `# STATUS & HELP`:

```python
    # ──────────────────────────────────────────────────────────────────
    # MULTI-AGENT COMMANDS
    # ──────────────────────────────────────────────────────────────────

    @app_commands.command(name="multi_agent", description="Kelola multi-agent session")
    @app_commands.describe(
        action="Action: 'start', 'stop', atau 'status'",
        persona1="Nama persona pertama",
        persona2="Nama persona kedua",
        max_turns="Jumlah maksimal turn (default: 10)",
    )
    async def multi_agent(
        self,
        interaction: discord.Interaction,
        action: str,
        persona1: str = "",
        persona2: str = "",
        max_turns: int = 10,
    ):
        from bot.multi_agent import MultiAgentSession

        bot = self.bot
        channel_id = interaction.channel_id

        if action.lower() == "start":
            if not persona1 or not persona2:
                await interaction.response.send_message(
                    "❌ Format: `/multi_agent start <persona1> <persona2>`",
                    ephemeral=True,
                )
                return

            p1 = bot.persona_manager.get(persona1)
            p2 = bot.persona_manager.get(persona2)

            if p1 is None or p2 is None:
                missing = []
                if p1 is None:
                    missing.append(persona1)
                if p2 is None:
                    missing.append(persona2)
                await interaction.response.send_message(
                    f"❌ Persona tidak ditemukan: {', '.join(missing)}",
                    ephemeral=True,
                )
                return

            if channel_id in bot.multi_agent_sessions:
                await interaction.response.send_message(
                    "❌ Sudah ada multi-agent session di channel ini.",
                    ephemeral=True,
                )
                return

            session = MultiAgentSession(
                channel_id=channel_id,
                personas=[p1, p2],
                max_turns=max_turns,
            )
            bot.multi_agent_sessions[channel_id] = session

            embed = discord.Embed(
                title="🎭 Multi-Agent Started",
                description=f"**{p1.name}** vs **{p2.name}**\nMax turns: {max_turns}",
                color=discord.Color.purple(),
            )
            await interaction.response.send_message(embed=embed)

            # Auto-generate first persona response
            await self._multi_agent_respond(channel_id, session)

        elif action.lower() == "stop":
            session = bot.multi_agent_sessions.pop(channel_id, None)
            if session:
                session.stop()
                await interaction.response.send_message("🛑 Multi-agent session dihentikan.")
            else:
                await interaction.response.send_message(
                    "📭 Tidak ada multi-agent session di channel ini.",
                    ephemeral=True,
                )

        elif action.lower() == "status":
            session = bot.multi_agent_sessions.get(channel_id)
            if session:
                embed = discord.Embed(
                    title="🎭 Multi-Agent Status",
                    description=session.status_text(),
                    color=discord.Color.purple(),
                )
                await interaction.response.send_message(embed=embed)
            else:
                await interaction.response.send_message(
                    "📭 Tidak ada multi-agent session di channel ini.",
                    ephemeral=True,
                )
        else:
            await interaction.response.send_message(
                "❌ Action tidak valid. Gunakan 'start', 'stop', atau 'status'.",
                ephemeral=True,
            )

    async def _multi_agent_respond(self, channel_id: int, session):
        """Generate response dari persona saat ini dalam multi-agent session."""
        bot = self.bot
        if bot.lm_client is None or not session.is_active():
            return

        persona = session.get_current_persona()

        if channel_id not in bot.memory_store:
            mem = ShortTermMemory(
                max_messages=Settings.MAX_SHORT_TERM_MESSAGES,
                session_id=f"multi_{channel_id}",
                summarize=True,
            )
            mem.set_lm_client(bot.lm_client)
            bot.memory_store[channel_id] = mem

        memory = bot.memory_store[channel_id]
        mood_state = bot.get_mood(channel_id)

        system_content = f"{persona.system_prompt}\n\n{mood_state.to_prompt()}"
        messages = [{"role": "system", "content": system_content}]
        messages.extend(memory.get_context())
        # Add a prompt to start the conversation
        if memory.count == 0:
            messages.append({"role": "user", "content": f"(Mulai percakapan sebagai {persona.name})"})
        else:
            messages.append({"role": "user", "content": f"({persona.name}, berikan responsimu)"})

        response = bot.lm_client.chat(messages)
        if response is None:
            return

        memory.add_assistant_message(f"[{persona.name}] {response}")

        if len(response) > 1900:
            response = response[:1900] + "..."

        channel = bot.get_channel(channel_id)
        if channel:
            embed = discord.Embed(
                title=f"{mood_state.mood.emoji} {persona.name}",
                description=response,
                color=mood_state.mood.discord_color,
            )
            embed.set_footer(text=f"Multi-Agent | {session.status_text()}")
            await channel.send(embed=embed)

        session.advance_turn()

        if not session.is_active():
            await channel.send(
                f"🏁 Multi-agent session selesai! "
                f"Total {session.turn_count} turns."
            )
            session.stop()
```

- [ ] **Step 6: Run tests**

Run: `cd C:\Coding\project\discord-chatbot && python -m pytest tests/test_multi_agent.py -v`
Expected: All tests pass

- [ ] **Step 7: Commit**

```bash
git add bot/multi_agent.py tests/test_multi_agent.py bot/events.py bot/client.py bot/commands.py
git commit -m "feat(fase3): add multi-agent group chat system"
```

---

### Task 4: Smart Context Window Management

**Files:**
- Create: `memory/context_window.py`
- Modify: `llm/lm_studio.py` — add `get_model_context_limit()`
- Modify: `bot/events.py` — use SmartContextManager
- Modify: `bot/commands.py` — use SmartContextManager
- Test: `tests/test_context_window.py`

- [ ] **Step 1: Write test `tests/test_context_window.py`**

```python
import pytest
from unittest.mock import MagicMock

from memory.context_window import SmartContextManager


class TestSmartContextManager:
    def test_assemble_basic(self):
        manager = SmartContextManager(model_limit=1000)
        result = manager.assemble(
            system="System prompt",
            rag_context="RAG memory",
            recent_messages=[{"role": "user", "content": "Hi"}],
            old_summaries=[],
        )
        assert "System prompt" in result
        assert "RAG memory" in result
        assert "Hi" in result

    def test_assemble_trims_when_over_limit(self):
        manager = SmartContextManager(model_limit=100)
        long_recent = [{"role": "user", "content": "A" * 200}]
        result = manager.assemble(
            system="System",
            rag_context="",
            recent_messages=long_recent,
            old_summaries=[],
        )
        assert "System" in result
        assert len(result) <= 100

    def test_assemble_priority_order(self):
        manager = SmartContextManager(model_limit=50)
        result = manager.assemble(
            system="S",
            rag_context="R",
            recent_messages=[{"role": "user", "content": "X"}],
            old_summaries=["Old summary"],
        )
        # System always first
        assert result.index("S") < result.index("R")

    def test_estimate_tokens_simple(self):
        manager = SmartContextManager(model_limit=1000)
        text = "Hello world this is a test"
        tokens = manager.estimate_tokens(text)
        assert tokens > 0
        # Rough estimate: ~1 token per 4 chars
        assert tokens <= len(text)

    def test_model_limit_default(self):
        manager = SmartContextManager()
        assert manager.model_limit == 4096  # default fallback
```

- [ ] **Step 2: Create `memory/context_window.py`**

```python
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class SmartContextManager:
    """Smart context window management dengan prioritas bertingkat.

    Priority: System > RAG > Recent > Old Summaries
    Auto-trim berdasarkan model context limit.
    """

    def __init__(self, model_limit: int = 4096):
        self.model_limit = model_limit

    def assemble(
        self,
        system: str,
        rag_context: str = "",
        recent_messages: list[dict] = None,
        old_summaries: list[str] = None,
    ) -> str:
        """Assemble prompt dengan prioritas bertingkat.

        Returns assembled prompt string.
        """
        recent_messages = recent_messages or []
        old_summaries = old_summaries or []

        # 1. System prompt (always included)
        parts = [system]
        current_len = self._estimate_tokens(system)

        # 2. RAG memories
        if rag_context:
            rag_len = self._estimate_tokens(rag_context)
            if current_len + rag_len <= self.model_limit:
                parts.append(rag_context)
                current_len += rag_len
            else:
                # Trim RAG to fit
                remaining = self.model_limit - current_len
                trimmed = self._trim_text(rag_context, remaining)
                if trimmed:
                    parts.append(trimmed)
                    current_len = self.model_limit

        # 3. Recent chat
        if recent_messages and current_len < self.model_limit:
            recent_text = self._format_messages(recent_messages)
            recent_len = self._estimate_tokens(recent_text)
            if current_len + recent_len <= self.model_limit:
                parts.append(recent_text)
                current_len += recent_len
            else:
                remaining = self.model_limit - current_len
                trimmed = self._trim_text(recent_text, remaining)
                if trimmed:
                    parts.append(trimmed)
                    current_len = self.model_limit

        # 4. Old summaries
        if old_summaries and current_len < self.model_limit:
            for summary in old_summaries:
                summary_len = self._estimate_tokens(summary)
                if current_len + summary_len <= self.model_limit:
                    parts.append(summary)
                    current_len += summary_len
                else:
                    break

        return "\n\n".join(parts)

    def _estimate_tokens(self, text: str) -> int:
        """Estimasi jumlah tokens. Rough: 1 token ≈ 4 chars."""
        return max(1, len(text) // 4)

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
        max_chars = max_tokens * 4
        if len(text) <= max_chars:
            return text
        return text[:max_chars] + "\n\n[...truncated to fit context window...]"
```

- [ ] **Step 3: Add `get_model_context_limit()` to `llm/lm_studio.py`**

Add this method to the `LMStudioClient` class:

```python
    def get_model_context_limit(self) -> int:
        """Dapatkan context limit dari model di LM Studio.
        
        Returns context length dalam tokens. Fallback ke 4096.
        """
        try:
            client = self._get_client()
            models = client.models.list()
            if models.data:
                model = models.data[0]
                # LM Studio may provide context_length in extra fields
                if hasattr(model, 'context_length'):
                    return model.context_length
                # Check metadata/extra fields
                if hasattr(model, 'extra') and model.extra:
                    ctx = model.extra.get("context_length") or model.extra.get("max_tokens")
                    if ctx:
                        return int(ctx)
        except Exception as e:
            logger.warning(f"Failed to get model context limit: {e}")
        
        return 4096  # default fallback
```

- [ ] **Step 4: Update `bot/events.py` — integrate SmartContextManager**

Replace the prompt assembly section in `_handle_chat`. The relevant section becomes:

```python
        # ── RAG ──
        rag_context = ""
        old_summaries = []
        if bot.ltm_client is not None:
            try:
                rag_results = bot.ltm_client.query_memories(
                    channel_id=channel_id,
                    query=message.content,
                    n_results=3,
                )
                if rag_results:
                    rag_parts = []
                    for item in rag_results:
                        rag_parts.append(f"- {item['document'][:200]}")
                    rag_context = "\n".join(rag_parts)
                    logger.debug(f"[{channel_id}] Found {len(rag_results)} relevant memories")

                # Get old summaries for context window
                all_memories = bot.ltm_client.query_memories(
                    channel_id=channel_id,
                    query=message.content,
                    n_results=5,
                )
                old_summaries = [m["document"] for m in all_memories if m.get("document")]
            except Exception as e:
                logger.warning(f"RAG query failed: {e}")

        # ── Mood ──
        mood_state = bot.get_mood(channel_id)
        mood_prompt = mood_state.to_prompt()

        # ── Relationship ──
        user_id = str(message.author.id)
        username = message.author.display_name
        rel_manager = self._get_relationship_manager()
        rel = rel_manager.get_or_create(user_id, username)
        rel_manager.increment_interaction(user_id)
        rel_prompt = RelationshipType.prompt_descriptor(rel.relationship_type, username)

        # ── Smart Context Assembly ──
        model_limit = bot.lm_client.get_model_context_limit()
        context_manager = SmartContextManager(model_limit=model_limit)

        system_base = f"{persona.get_full_system_prompt()}\n\n{mood_prompt}\n\n{rel_prompt}"

        assembled_prompt = context_manager.assemble(
            system=system_base,
            rag_context=rag_context,
            recent_messages=memory.get_context(),
            old_summaries=old_summaries,
        )

        async with message.channel.typing():
            messages = [{"role": "system", "content": assembled_prompt}]
            messages.append({"role": "user", "content": message.content})
```

Also add the import at the top:
```python
from memory.context_window import SmartContextManager
```

- [ ] **Step 5: Update `bot/commands.py` — integrate SmartContextManager**

In the `/chat` command, replace the prompt assembly section. Add import at top:
```python
from memory.context_window import SmartContextManager
```

Replace the RAG + assembly section with:

```python
        # RAG + Smart Context
        rag_context = ""
        old_summaries = []
        if bot.ltm_client is not None:
            try:
                rag_results = bot.ltm_client.query_memories(
                    channel_id=channel_id,
                    query=message,
                    n_results=3,
                )
                if rag_results:
                    rag_parts = []
                    for item in rag_results:
                        rag_parts.append(f"- {item['document'][:200]}")
                    rag_context = "\n".join(rag_parts)

                all_memories = bot.ltm_client.query_memories(
                    channel_id=channel_id,
                    query=message,
                    n_results=5,
                )
                old_summaries = [m["document"] for m in all_memories if m.get("document")]
            except Exception as e:
                logger.warning(f"RAG query failed: {e}")

        mood_state = bot.get_mood(channel_id)
        mood_prompt = mood_state.to_prompt()

        model_limit = bot.lm_client.get_model_context_limit()
        context_manager = SmartContextManager(model_limit=model_limit)

        system_base = f"{persona.get_full_system_prompt()}\n\n{mood_prompt}"
        recent_msgs = memory.get_context()

        assembled_prompt = context_manager.assemble(
            system=system_base,
            rag_context=rag_context,
            recent_messages=recent_msgs,
            old_summaries=old_summaries,
        )

        messages = [{"role": "system", "content": assembled_prompt}]
        messages.append({"role": "user", "content": message})
```

- [ ] **Step 6: Run tests**

Run: `cd C:\Coding\project\discord-chatbot && python -m pytest tests/test_context_window.py -v`
Expected: All tests pass

- [ ] **Step 7: Commit**

```bash
git add memory/context_window.py tests/test_context_window.py llm/lm_studio.py bot/events.py bot/commands.py
git commit -m "feat(fase3): add smart context window management"
```

---

### Task 5: Runtime Persona Tweaks + Scenario Mode

**Files:**
- Modify: `persona/manager.py` — add PersonaTweak, Scenario classes, methods
- Modify: `bot/commands.py` — add `/tweak`, `/untweak`, `/scenario` commands
- Test: `tests/test_persona_tweaks.py`

- [ ] **Step 1: Write test `tests/test_persona_tweaks.py`**

```python
import pytest
from persona.manager import Persona, PersonaManager, PersonaTweak, Scenario


class TestPersonaTweak:
    def test_create_tweak(self):
        tweak = PersonaTweak(trait="personality", value="more_aggressive", intensity=7)
        assert tweak.trait == "personality"
        assert tweak.value == "more_aggressive"
        assert tweak.intensity == 7

    def test_to_prompt(self):
        tweak = PersonaTweak(trait="speech_style", value="more_formal", intensity=5)
        prompt = tweak.to_prompt()
        assert "speech_style" in prompt
        assert "more_formal" in prompt
        assert "5" in prompt


class TestScenario:
    def test_create_scenario(self):
        scenario = Scenario(setting="haunted hospital", situation="You wake up in an old hospital")
        assert scenario.setting == "haunted hospital"
        assert scenario.situation == "You wake up in an old hospital"

    def test_to_prompt(self):
        scenario = Scenario(setting="cafe", situation="It's raining outside")
        prompt = scenario.to_prompt()
        assert "cafe" in prompt
        assert "raining" in prompt


class TestPersonaWithTweaks:
    def test_persona_has_tweaks(self):
        p = Persona("Test", "prompt")
        assert p.tweaks == []
        assert p.scenario is None

    def test_add_tweak(self):
        p = Persona("Test", "prompt")
        p.add_tweak(PersonaTweak("personality", "aggressive", 7))
        assert len(p.tweaks) == 1

    def test_clear_tweaks(self):
        p = Persona("Test", "prompt")
        p.add_tweak(PersonaTweak("a", "b", 1))
        p.add_tweak(PersonaTweak("c", "d", 2))
        p.clear_tweaks()
        assert p.tweaks == []

    def test_set_scenario(self):
        p = Persona("Test", "prompt")
        p.set_scenario(Scenario("cafe", "raining"))
        assert p.scenario is not None
        assert p.scenario.setting == "cafe"

    def test_clear_scenario(self):
        p = Persona("Test", "prompt")
        p.set_scenario(Scenario("cafe", "raining"))
        p.clear_scenario()
        assert p.scenario is None

    def test_get_full_system_prompt(self):
        p = Persona("Test", "Original prompt")
        p.add_tweak(PersonaTweak("personality", "aggressive", 7))
        p.set_scenario(Scenario("cafe", "raining"))

        full = p.get_full_system_prompt()
        assert "Original prompt" in full
        assert "aggressive" in full
        assert "cafe" in full
        assert "raining" in full


class TestPersonaManagerTweaks:
    def test_apply_tweak(self):
        pm = PersonaManager("Test")
        pm.apply_tweak("Test", "personality", "friendly", 5)
        persona = pm.get("Test")
        assert len(persona.tweaks) == 1

    def test_clear_tweaks(self):
        pm = PersonaManager("Test")
        pm.apply_tweak("Test", "a", "b", 1)
        pm.clear_tweaks("Test")
        persona = pm.get("Test")
        assert persona.tweaks == []

    def test_set_scenario(self):
        pm = PersonaManager("Test")
        pm.set_scenario("Test", "cafe", "raining")
        persona = pm.get("Test")
        assert persona.scenario is not None

    def test_clear_scenario(self):
        pm = PersonaManager("Test")
        pm.set_scenario("Test", "cafe", "raining")
        pm.clear_scenario("Test")
        persona = pm.get("Test")
        assert persona.scenario is None
```

- [ ] **Step 2: Update `persona/manager.py`**

Add these classes and methods. First, add imports at the top:
```python
from dataclasses import dataclass, field
from typing import Optional
```

Add after the `Persona` class definition (before `PersonaManager`):

```python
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
```

Update the `Persona` class to include tweaks and scenario:

```python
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
```

Add these methods to `PersonaManager` (before `list_exportable`):

```python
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
```

- [ ] **Step 3: Update `bot/events.py` — use `get_full_system_prompt()`**

In `_handle_chat`, the system_base already uses `persona.get_full_system_prompt()` (from Task 4). No change needed.

In `_handle_multi_agent`, update the system_content to use `get_full_system_prompt()`:
Change:
```python
system_content = f"{persona.system_prompt}\n\n{mood_prompt}"
```
to:
```python
system_content = f"{persona.get_full_system_prompt()}\n\n{mood_prompt}"
```

- [ ] **Step 4: Add `/tweak` and `/scenario` commands to `bot/commands.py`**

Add before `# STATUS & HELP`:

```python
    # ──────────────────────────────────────────────────────────────────
    # TWEAK & SCENARIO COMMANDS
    # ──────────────────────────────────────────────────────────────────

    @app_commands.command(name="tweak", description="Ubah trait persona sementara")
    @app_commands.describe(
        persona="Nama persona",
        trait="Trait yang diubah (personality, speech_style, mood_bias)",
        value="Nilai baru (more_aggressive, more_formal, dll)",
        intensity="Intensitas 1-10",
    )
    async def tweak(
        self,
        interaction: discord.Interaction,
        persona: str,
        trait: str,
        value: str,
        intensity: int = 5,
    ):
        intensity = max(1, min(10, intensity))
        success = self.bot.persona_manager.apply_tweak(persona, trait, value, intensity)
        if success:
            p = self.bot.persona_manager.get(persona)
            tweaks_text = "\n".join(f"- {t.trait}: {t.value} ({t.intensity}/10)" for t in p.tweaks)
            embed = discord.Embed(
                title="🔧 Tweak Applied",
                description=f"**{persona}** tweaked:\n{tweaks_text}",
                color=discord.Color.orange(),
            )
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message(
                f"❌ Persona '{persona}' tidak ditemukan.", ephemeral=True
            )

    @app_commands.command(name="untweak", description="Hapus semua tweak dari persona")
    @app_commands.describe(persona="Nama persona")
    async def untweak(self, interaction: discord.Interaction, persona: str):
        success = self.bot.persona_manager.clear_tweaks(persona)
        if success:
            await interaction.response.send_message(f"🗑️ Semua tweak untuk **{persona}** dihapus.")
        else:
            await interaction.response.send_message(
                f"❌ Persona '{persona}' tidak ditemukan.", ephemeral=True
            )

    @app_commands.command(name="scenario", description="Set scenario untuk persona")
    @app_commands.describe(
        persona="Nama persona",
        action="Action: 'set' atau 'clear'",
        setting="Setting adegan (misal: 'haunted hospital')",
        situation="Situasi (misal: 'Kamu terbangun dan melihat bayangan')",
    )
    async def scenario(
        self,
        interaction: discord.Interaction,
        persona: str,
        action: str,
        setting: str = "",
        situation: str = "",
    ):
        if action.lower() == "set":
            if not setting or not situation:
                await interaction.response.send_message(
                    "❌ Format: `/scenario set <persona> <setting> <situation>`",
                    ephemeral=True,
                )
                return
            success = self.bot.persona_manager.set_scenario(persona, setting, situation)
            if success:
                embed = discord.Embed(
                    title="🎬 Scenario Set",
                    description=f"**{persona}**\nSetting: {setting}\nSituation: {situation}",
                    color=discord.Color.gold(),
                )
                await interaction.response.send_message(embed=embed)
            else:
                await interaction.response.send_message(
                    f"❌ Persona '{persona}' tidak ditemukan.", ephemeral=True
                )
        elif action.lower() == "clear":
            success = self.bot.persona_manager.clear_scenario(persona)
            if success:
                await interaction.response.send_message(f"🗑️ Scenario untuk **{persona}** dihapus.")
            else:
                await interaction.response.send_message(
                    f"❌ Persona '{persona}' tidak ditemukan.", ephemeral=True
                )
        else:
            await interaction.response.send_message(
                "❌ Action tidak valid. Gunakan 'set' atau 'clear'.", ephemeral=True
            )
```

- [ ] **Step 5: Run tests**

Run: `cd C:\Coding\project\discord-chatbot && python -m pytest tests/test_persona_tweaks.py -v`
Expected: All tests pass

- [ ] **Step 6: Commit**

```bash
git add persona/manager.py tests/test_persona_tweaks.py bot/events.py bot/commands.py
git commit -m "feat(fase3): add runtime persona tweaks and scenario mode"
```

---

### Task 6: User Relationship Tracking

**Files:**
- Create: `memory/relationships.py`
- Modify: `bot/events.py` — add relationship auto-detect + injection
- Modify: `bot/commands.py` — add `/relationship` commands
- Test: `tests/test_relationships.py`

- [ ] **Step 1: Write test `tests/test_relationships.py`**

```python
import pytest
import os
import tempfile
from unittest.mock import MagicMock

from memory.relationships import RelationshipManager, RelationshipType


class TestRelationshipType:
    def test_from_string_valid(self):
        assert RelationshipType.from_string("stranger") == RelationshipType.STRANGER
        assert RelationshipType.from_string("FRIEND") == RelationshipType.FRIEND
        assert RelationshipType.from_string("best_friend") == RelationshipType.BEST_FRIEND

    def test_from_string_invalid(self):
        assert RelationshipType.from_string("unknown") is None

    def test_prompt_descriptor(self):
        rel = RelationshipType.BEST_FRIEND
        prompt = rel.prompt_descriptor("John")
        assert "John" in prompt
        assert "best friend" in prompt.lower()


class TestRelationshipManager:
    @pytest.fixture
    def manager(self):
        db_path = os.path.join(tempfile.gettempdir(), "test_relationships.db")
        mgr = RelationshipManager(db_path=db_path)
        yield mgr
        mgr.close()
        if os.path.exists(db_path):
            os.remove(db_path)

    def test_get_or_create_new_user(self, manager):
        rel = manager.get_or_create("user123", "TestUser")
        assert rel.user_id == "user123"
        assert rel.relationship_type == RelationshipType.STRANGER
        assert rel.interaction_count == 0

    def test_increment_interaction(self, manager):
        manager.get_or_create("user123", "TestUser")
        manager.increment_interaction("user123")
        rel = manager.get("user123")
        assert rel.interaction_count == 1

    def test_update_relationship(self, manager):
        manager.get_or_create("user123", "TestUser")
        manager.update_relationship("user123", RelationshipType.FRIEND, "Nice person")
        rel = manager.get("user123")
        assert rel.relationship_type == RelationshipType.FRIEND
        assert "Nice person" in rel.notes

    def test_list_all(self, manager):
        manager.get_or_create("u1", "User1")
        manager.get_or_create("u2", "User2")
        all_rels = manager.list_all()
        assert len(all_rels) == 2

    def test_set_relationship_manual(self, manager):
        manager.get_or_create("user123", "TestUser")
        manager.set_relationship("user123", "rival")
        rel = manager.get("user123")
        assert rel.relationship_type == RelationshipType.RIVAL

    def test_set_relationship_invalid(self, manager):
        manager.get_or_create("user123", "TestUser")
        result = manager.set_relationship("user123", "unknown_type")
        assert result is False
```

- [ ] **Step 2: Create `memory/relationships.py`**

```python
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

RELATIONSHIP_DETECTION_PROMPT = """
Based on this interaction between a user and a character, determine the relationship type.
Choose ONE from: stranger, acquaintance, friend, best_friend, rival, enemy.

Respond with ONLY the relationship type (lowercase), nothing else.
""".strip()


class RelationshipType:
    STRANGER = "stranger"
    ACQUAINTANCE = "acquaintance"
    FRIEND = "friend"
    BEST_FRIEND = "best_friend"
    RIVAL = "rival"
    ENEMY = "enemy"

    VALID_TYPES = {STRANGER, ACQUAINTANCE, FRIEND, BEST_FRIEND, RIVAL, ENEMY}

    @classmethod
    def from_string(cls, value: str) -> Optional[str]:
        return value.lower() if value.lower() in cls.VALID_TYPES else None

    @classmethod
    def prompt_descriptor(cls, rel_type: str, username: str) -> str:
        descriptors = {
            cls.STRANGER: f"{username} is a stranger to you. You don't know them yet.",
            cls.ACQUAINTANCE: f"{username} is an acquaintance. You've met a few times.",
            cls.FRIEND: f"{username} is your friend. Speak warmly and casually.",
            cls.BEST_FRIEND: f"{username} is your best friend. Be very open and familiar.",
            cls.RIVAL: f"{username} is your rival. Be competitive and slightly confrontational.",
            cls.ENEMY: f"{username} is your enemy. Be cold and hostile.",
        }
        return descriptors.get(rel_type, f"{username} is someone you know.")


@dataclass
class Relationship:
    user_id: str
    username: str
    relationship_type: str = "stranger"
    interaction_count: int = 0
    last_interaction: str = ""
    notes: str = ""


class RelationshipManager:
    """Manage user relationships menggunakan SQLite."""

    def __init__(self, db_path: str = "./data/relationships.db"):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_db()
        logger.info(f"RelationshipManager initialized at {db_path}")

    def _init_db(self) -> None:
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS relationships (
                user_id TEXT PRIMARY KEY,
                username TEXT,
                relationship_type TEXT DEFAULT 'stranger',
                interaction_count INTEGER DEFAULT 0,
                last_interaction TEXT,
                notes TEXT DEFAULT ''
            )
        """)
        self._conn.commit()

    def get(self, user_id: str) -> Optional[Relationship]:
        row = self._conn.execute(
            "SELECT * FROM relationships WHERE user_id = ?", (user_id,)
        ).fetchone()
        if row:
            return Relationship(**dict(row))
        return None

    def get_or_create(self, user_id: str, username: str = "") -> Relationship:
        rel = self.get(user_id)
        if rel:
            return rel
        now = datetime.now().isoformat()
        self._conn.execute(
            "INSERT INTO relationships (user_id, username, last_interaction) VALUES (?, ?, ?)",
            (user_id, username, now),
        )
        self._conn.commit()
        return Relationship(user_id=user_id, username=username)

    def increment_interaction(self, user_id: str) -> None:
        now = datetime.now().isoformat()
        self._conn.execute(
            "UPDATE relationships SET interaction_count = interaction_count + 1, last_interaction = ? WHERE user_id = ?",
            (now, user_id),
        )
        self._conn.commit()

    def update_relationship(self, user_id: str, rel_type: str, notes: str = "") -> bool:
        if rel_type not in RelationshipType.VALID_TYPES:
            return False
        self._conn.execute(
            "UPDATE relationships SET relationship_type = ?, notes = ? WHERE user_id = ?",
            (rel_type, notes, user_id),
        )
        self._conn.commit()
        return True

    def set_relationship(self, user_id: str, rel_type: str) -> bool:
        """Set relationship type manually."""
        normalized = RelationshipType.from_string(rel_type)
        if not normalized:
            return False
        self._conn.execute(
            "UPDATE relationships SET relationship_type = ? WHERE user_id = ?",
            (normalized, user_id),
        )
        self._conn.commit()
        return True

    def list_all(self) -> list[Relationship]:
        rows = self._conn.execute("SELECT * FROM relationships").fetchall()
        return [Relationship(**dict(r)) for r in rows]

    def close(self) -> None:
        self._conn.close()
```

- [ ] **Step 3: Add relationship detector to `bot/events.py`**

Add to the Events class `__init__`:
```python
        self._relationship_manager = None
```

Add method:
```python
    def _get_relationship_manager(self):
        if self._relationship_manager is None:
            from memory.relationships import RelationshipManager
            self._relationship_manager = RelationshipManager()
        return self._relationship_manager
```

In `_handle_chat`, ADD relationship tracking BEFORE the RAG section:

```python
        # ── Relationship ──
        user_id = str(message.author.id)
        username = message.author.display_name
        rel_manager = self._get_relationship_manager()
        rel = rel_manager.get_or_create(user_id, username)
        rel_manager.increment_interaction(user_id)
        rel_prompt = RelationshipType.prompt_descriptor(
            rel.relationship_type, username
        )
```

Then AFTER the reply is sent and BEFORE summarization, add auto-detect:

```python
            # ── Relationship Auto-Detect ──
            if rel.interaction_count > 2 and bot.lm_client:
                try:
                    from memory.relationships import RELATIONSHIP_DETECTION_PROMPT
                    detect_messages = [
                        {"role": "system", "content": RELATIONSHIP_DETECTION_PROMPT},
                        {"role": "user", "content": f"User: {message.content}\nCharacter: {response}"},
                    ]
                    detected = bot.lm_client.chat(detect_messages, temperature=0.1, max_tokens=20)
                    if detected:
                        new_rel = RelationshipType.from_string(detected.strip())
                        if new_rel and new_rel != rel.relationship_type:
                            rel_manager.update_relationship(user_id, new_rel, "Auto-detected")
                except Exception as e:
                    logger.warning(f"Relationship detection failed: {e}")
```

Update the system assembly to include relationship. Change:
```python
system_base = f"{persona.get_full_system_prompt()}\n\n{mood_prompt}"
```
to:
```python
system_base = f"{persona.get_full_system_prompt()}\n\n{mood_prompt}\n\n{rel_prompt}"
```

Add import at top:
```python
from memory.relationships import RelationshipType
```

- [ ] **Step 4: Add `/relationship` commands to `bot/commands.py`**

```python
    # ──────────────────────────────────────────────────────────────────
    # RELATIONSHIP COMMANDS
    # ──────────────────────────────────────────────────────────────────

    @app_commands.command(name="relationship", description="Kelola relasi dengan user")
    @app_commands.describe(
        action="Action: 'set', 'list', atau 'view'",
        user_id="Discord user ID",
        rel_type="Tipe relasi (stranger, acquaintance, friend, best_friend, rival, enemy)",
    )
    @app_commands.choices(
        rel_type=[
            app_commands.Choice(name="Stranger", value="stranger"),
            app_commands.Choice(name="Acquaintance", value="acquaintance"),
            app_commands.Choice(name="Friend", value="friend"),
            app_commands.Choice(name="Best Friend", value="best_friend"),
            app_commands.Choice(name="Rival", value="rival"),
            app_commands.Choice(name="Enemy", value="enemy"),
        ]
    )
    async def relationship(
        self,
        interaction: discord.Interaction,
        action: str,
        user_id: str = "",
        rel_type: str = "",
    ):
        from memory.relationships import RelationshipManager, RelationshipType

        rel_manager = self._get_relationship_manager()

        if action.lower() == "set":
            if not user_id or not rel_type:
                await interaction.response.send_message(
                    "❌ Format: `/relationship set <user_id> <rel_type>`",
                    ephemeral=True,
                )
                return
            success = rel_manager.set_relationship(user_id, rel_type)
            if success:
                await interaction.response.send_message(
                    f"✅ Relasi user `{user_id}` diubah ke **{rel_type}**."
                )
            else:
                await interaction.response.send_message(
                    f"❌ Tipe relasi '{rel_type}' tidak valid.", ephemeral=True
                )

        elif action.lower() == "list":
            all_rels = rel_manager.list_all()
            if not all_rels:
                await interaction.response.send_message("📭 Belum ada relasi tersimpan.")
                return
            lines = []
            for r in all_rels:
                lines.append(
                    f"**{r.username}** ({r.user_id}): {r.relationship_type} "
                    f"| {r.interaction_count} interactions"
                )
            embed = discord.Embed(
                title="👥 Relationship List",
                description="\n".join(lines),
                color=discord.Color.blue(),
            )
            await interaction.response.send_message(embed=embed)

        elif action.lower() == "view":
            if not user_id:
                await interaction.response.send_message(
                    "❌ Format: `/relationship view <user_id>`", ephemeral=True
                )
                return
            rel = rel_manager.get(user_id)
            if rel:
                embed = discord.Embed(
                    title=f"👤 {rel.username}",
                    description=(
                        f"Type: **{rel.relationship_type}**\n"
                        f"Interactions: {rel.interaction_count}\n"
                        f"Notes: {rel.notes or 'None'}"
                    ),
                    color=discord.Color.blue(),
                )
                await interaction.response.send_message(embed=embed)
            else:
                await interaction.response.send_message(
                    f"❌ User `{user_id}` tidak ditemukan.", ephemeral=True
                )
        else:
            await interaction.response.send_message(
                "❌ Action tidak valid. Gunakan 'set', 'list', atau 'view'.", ephemeral=True
            )
```

Add helper method to Commands cog:
```python
    def _get_relationship_manager(self):
        """Get shared relationship manager from events cog."""
        events_cog = self.bot.get_cog("Events")
        if events_cog:
            return events_cog._get_relationship_manager()
        from memory.relationships import RelationshipManager
        return RelationshipManager()
```

- [ ] **Step 5: Run tests**

Run: `cd C:\Coding\project\discord-chatbot && python -m pytest tests/test_relationships.py -v`
Expected: All tests pass

- [ ] **Step 6: Commit**

```bash
git add memory/relationships.py tests/test_relationships.py bot/events.py bot/commands.py
git commit -m "feat(fase3): add user relationship tracking with SQLite"
```

---

### Task 7: Proactive Messaging

**Files:**
- Create: `bot/proactive.py`
- Modify: `main.py` — start scheduler
- Modify: `bot/client.py` — track user activity
- Test: `tests/test_proactive.py`

- [ ] **Step 1: Write test `tests/test_proactive.py`**

```python
import pytest
from unittest.mock import MagicMock, AsyncMock
from datetime import datetime, timedelta

from bot.proactive import ProactiveMessageScheduler


class TestProactiveMessageScheduler:
    def test_create_scheduler(self):
        scheduler = ProactiveMessageScheduler(rel_manager=None)
        assert scheduler is not None

    def test_track_user_activity(self):
        scheduler = ProactiveMessageScheduler(rel_manager=None)
        scheduler.track_activity("user123")
        assert "user123" in scheduler.last_activity

    def test_should_send_proactive(self):
        scheduler = ProactiveMessageScheduler(rel_manager=None)
        scheduler.last_activity["user123"] = datetime.now() - timedelta(hours=25)
        scheduler.last_proactive["user123"] = datetime.now() - timedelta(hours=25)
        assert scheduler.should_send_proactive("user123") is True

    def test_should_not_send_too_soon(self):
        scheduler = ProactiveMessageScheduler(rel_manager=None)
        scheduler.last_activity["user123"] = datetime.now() - timedelta(hours=1)
        assert scheduler.should_send_proactive("user123") is False

    def test_should_not_send_already_sent_today(self):
        scheduler = ProactiveMessageScheduler(rel_manager=None)
        scheduler.last_activity["user123"] = datetime.now() - timedelta(hours=25)
        scheduler.last_proactive["user123"] = datetime.now() - timedelta(hours=1)
        assert scheduler.should_send_proactive("user123") is False

    def test_get_inactive_users(self):
        scheduler = ProactiveMessageScheduler(rel_manager=None)
        scheduler.last_activity["user1"] = datetime.now() - timedelta(hours=25)
        scheduler.last_activity["user2"] = datetime.now() - timedelta(hours=1)
        inactive = scheduler.get_inactive_users(hours=24)
        assert "user1" in inactive
        assert "user2" not in inactive
```

- [ ] **Step 2: Create `bot/proactive.py`**

```python
import logging
from datetime import datetime, timedelta
from typing import Optional

logger = logging.getLogger(__name__)

PROACTIVE_MESSAGES = [
    "Hei, udah lama ga ngobrol. Kangen nih... 😊",
    "Kemana aja? Kok ngilang? 😐",
    "Hai! Aku kangen ngobrol sama kamu. Ada yang mau diceritain?",
    "Udah lama ya kita ga ngobrol. Gimana kabarnya?",
    "Hey! I miss our conversations. Come chat with me!",
]


class ProactiveMessageScheduler:
    """Schedule proactive messages ke user yang inactive."""

    def __init__(self, rel_manager=None, interval_hours: int = 1, inactive_threshold_hours: int = 24):
        self.rel_manager = rel_manager
        self.interval_hours = interval_hours
        self.inactive_threshold_hours = inactive_threshold_hours
        self.last_activity: dict[str, datetime] = {}
        self.last_proactive: dict[str, datetime] = {}
        self._running = False

    def track_activity(self, user_id: str) -> None:
        """Track kapan terakhir user aktif."""
        self.last_activity[user_id] = datetime.now()

    def should_send_proactive(self, user_id: str) -> bool:
        """Cek apakah boleh kirim proactive message ke user."""
        last_active = self.last_activity.get(user_id)
        if last_active is None:
            return False

        now = datetime.now()
        inactive_duration = now - last_active

        if inactive_duration < timedelta(hours=self.inactive_threshold_hours):
            return False

        last_proactive = self.last_proactive.get(user_id)
        if last_proactive:
            time_since_proactive = now - last_proactive
            if time_since_proactive < timedelta(hours=self.inactive_threshold_hours):
                return False

        return True

    def get_inactive_users(self, hours: int = None) -> list[str]:
        """Return list user_id yang inactive selama threshold hours."""
        threshold = hours or self.inactive_threshold_hours
        now = datetime.now()
        inactive = []
        for user_id, last_active in self.last_activity.items():
            if now - last_active > timedelta(hours=threshold):
                if self.should_send_proactive(user_id):
                    inactive.append(user_id)
        return inactive

    def mark_proactive_sent(self, user_id: str) -> None:
        """Tandai bahwa proactive message sudah dikirim ke user."""
        self.last_proactive[user_id] = datetime.now()

    def get_message_index(self, user_id: str) -> int:
        """Get message index untuk variasi pesan."""
        count = sum(1 for uid, ts in self.last_proactive.items() if uid == user_id)
        return count % len(PROACTIVE_MESSAGES)
```

- [ ] **Step 3: Update `bot/client.py`**

Add to `__init__`:
```python
        # Fase 3: Proactive messaging
        self.proactive_scheduler = None
```

- [ ] **Step 4: Update `main.py`**

Add imports:
```python
from bot.proactive import ProactiveMessageScheduler
```

Before `bot.run()`, add:
```python
    # Proactive Messaging Scheduler
    proactive_scheduler = ProactiveMessageScheduler(
        rel_manager=None,  # Will be set from events cog
        inactive_threshold_hours=24,
    )
    bot.proactive_scheduler = proactive_scheduler
    logger.info("Proactive messaging scheduler initialized (24h threshold)")
```

- [ ] **Step 5: Run tests**

Run: `cd C:\Coding\project\discord-chatbot && python -m pytest tests/test_proactive.py -v`
Expected: All tests pass

- [ ] **Step 6: Commit**

```bash
git add bot/proactive.py tests/test_proactive.py bot/client.py main.py
git commit -m "feat(fase3): add proactive messaging scheduler"
```

---

### Task 8: Settings, Config & Final Integration

**Files:**
- Modify: `config/settings.py` — add new env vars
- Modify: `.env.example` — document new vars
- Modify: `main.py` — update version string
- Verify: All imports work

- [ ] **Step 1: Update `config/settings.py`**

Replace the entire file:

```python
import os
from dotenv import load_dotenv

load_dotenv()


def get_int_env(key: str, default: int) -> int:
    val = os.getenv(key)
    if val is None:
        return default
    try:
        return int(val)
    except ValueError:
        return default


def get_float_env(key: str, default: float) -> float:
    val = os.getenv(key)
    if val is None:
        return default
    try:
        return float(val)
    except ValueError:
        return default


class Settings:
    # Discord
    DISCORD_TOKEN: str = os.getenv("DISCORD_TOKEN", "")

    # LM Studio
    LM_STUDIO_URL: str = os.getenv("LM_STUDIO_URL", "http://127.0.0.1:1234")
    LM_STUDIO_MODEL: str = os.getenv("LM_STUDIO_MODEL", "")
    LM_STUDIO_TIMEOUT: int = get_int_env("LM_STUDIO_TIMEOUT", 60)

    # Bot
    DEFAULT_PERSONA_NAME: str = os.getenv("DEFAULT_PERSONA_NAME", "Assistant")
    MAX_SHORT_TERM_MESSAGES: int = get_int_env("MAX_SHORT_TERM_MESSAGES", 20)

    # LM Studio - summarization
    LM_STUDIO_SUMMARY_MODEL: str = os.getenv("LM_STUDIO_SUMMARY_MODEL", "")

    # ChromaDB
    CHROMA_DB_PATH: str = os.getenv("CHROMA_DB_PATH", "./chroma_db")

    # Persona Images
    PERSONA_IMAGES_DIR: str = os.getenv("PERSONA_IMAGES_DIR", "./persona_images")

    # Fase 3: Proactive Messaging
    PROACTIVE_ENABLED: bool = os.getenv("PROACTIVE_ENABLED", "false").lower() == "true"
    PROACTIVE_INTERVAL_HOURS: int = get_int_env("PROACTIVE_INTERVAL_HOURS", 1)
    PROACTIVE_THRESHOLD_HOURS: int = get_int_env("PROACTIVE_THRESHOLD_HOURS", 24)

    # Fase 3: Relationship DB
    RELATIONSHIP_DB_PATH: str = os.getenv("RELATIONSHIP_DB_PATH", "./data/relationships.db")

    @classmethod
    def validate(cls) -> list[str]:
        errors: list[str] = []
        if not cls.DISCORD_TOKEN:
            errors.append("DISCORD_TOKEN tidak boleh kosong. Set di .env file.")
        return errors
```

- [ ] **Step 2: Update `.env.example`**

Replace the entire file:

```
# Discord Bot Token (dari https://discord.com/developers/applications)
DISCORD_TOKEN=your_discord_token_here

# LM Studio Configuration
LM_STUDIO_URL=http://127.0.0.1:1234
LM_STUDIO_MODEL=
LM_STUDIO_SUMMARY_MODEL=
LM_STUDIO_TIMEOUT=60

# Bot Configuration
DEFAULT_PERSONA_NAME=Assistant
MAX_SHORT_TERM_MESSAGES=20

# ChromaDB / Long-term Memory
CHROMA_DB_PATH=./chroma_db

# Persona Images Directory
PERSONA_IMAGES_DIR=./persona_images

# Fase 3: Proactive Messaging
PROACTIVE_ENABLED=false
PROACTIVE_INTERVAL_HOURS=1
PROACTIVE_THRESHOLD_HOURS=24

# Fase 3: Relationship Database
RELATIONSHIP_DB_PATH=./data/relationships.db
```

- [ ] **Step 3: Update `main.py` version string**

Change line 39 from:
```python
    logger.info("Initializing PersonaBot Fase 2...")
```
to:
```python
    logger.info("Initializing PersonaBot Fase 3...")
```

- [ ] **Step 4: Create `data/` directory**

```bash
mkdir -p data
```

- [ ] **Step 5: Verify all imports**

Run: `cd C:\Coding\project\discord-chatbot && python -c "
from config.settings import Settings
from mood.types import MoodType, MoodState
from mood.detector import MoodDetector
from bot.multi_agent import MultiAgentSession
from bot.proactive import ProactiveMessageScheduler
from memory.context_window import SmartContextManager
from memory.relationships import RelationshipManager
from persona.manager import Persona, PersonaManager, PersonaTweak, Scenario
from bot.client import PersonaBot
from bot.commands import Commands
from bot.events import Events
from llm.lm_studio import LMStudioClient
print('ALL IMPORTS OK')
"`

Expected: `ALL IMPORTS OK`

- [ ] **Step 6: Run all tests**

Run: `cd C:\Coding\project\discord-chatbot && python -m pytest tests/ -v`
Expected: All tests pass

- [ ] **Step 7: Final commit**

```bash
git add config/settings.py .env.example main.py data/
git commit -m "feat(fase3): update settings, config, and finalize integration"
```

---

## Self-Review Checklist

- [ ] All 7 spec features covered by tasks
- [ ] No placeholders (TBD, TODO, "implement later")
- [ ] Type consistency across tasks (MoodType, PersonaTweak, Scenario, RelationshipType)
- [ ] All test files have actual test code
- [ ] All code blocks are complete and ready to copy
- [ ] File paths match existing codebase structure
- [ ] Commands follow existing patterns (app_commands, embeds, ephemeral)
