# PersonaBot

> Discord AI Roleplay Bot — Local-first, memory-powered, personality-driven.

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Tests: 54 passing](https://img.shields.io/badge/tests-54%20passing-brightgreen.svg)](tests/)

PersonaBot is a Discord bot that plays characters with **long-term memory**, **dynamic mood**, and **multi-agent conversations** — all running locally via [LM Studio](https://lmstudio.ai/). No cloud APIs, no per-token costs, full privacy.

---

## Features

| Feature | Description |
|---|---|
| **AI Roleplay** | Chat with any character powered by local LLMs via LM Studio |
| **Long-term Memory** | ChromaDB vector store with semantic search (RAG) — bot remembers conversations from weeks ago |
| **Auto-Scraping** | Learn a character from a Fandom Wiki URL — bot extracts lore and builds a persona automatically |
| **Dynamic Mood** | 6 moods (happy, sad, angry, playful, embarrassed, neutral) detected from conversation and reflected in Discord status |
| **Multi-Agent Chat** | Put two personas in one channel and watch them talk to each other |
| **Smart Context** | Priority-based context assembly (System > RAG > Recent > Summaries) with auto-trim to fit model limits |
| **Runtime Tweaks** | Change personality traits on the fly without rebuilding the persona |
| **Scenario Mode** | Inject story settings into roleplay (e.g. "haunted hospital", "battle arena") |
| **Relationship Tracking** | Bot treats each user differently based on stored relationship type (stranger → best friend → rival → enemy) |
| **Proactive Messaging** | Bot sends DMs to inactive users ("Hey, where have you been?") |
| **Persona Export/Import** | Share personas as JSON files |

---

## Quick Start

### Prerequisites

- **Python 3.12+**
- **LM Studio** running locally with a model loaded
- **Discord Bot Token** ([create one here](https://discord.com/developers/applications))

### 1. Install

```bash
git clone https://github.com/yourusername/personabot.git
cd personabot
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
```

Edit `.env`:

```env
DISCORD_TOKEN=your_discord_token_here
LM_STUDIO_URL=http://127.0.0.1:1234
```

### 3. Run

```bash
python main.py
```

### 4. Chat

In Discord, type:

```
/persona_create name: Naruto prompt: You are Naruto Uzumaki...
/persona_switch name: Naruto
/chat message: Hey, what's your dream?
```

---

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐
│  Discord    │────▶│  PersonaBot  │────▶│  LM Studio   │
│  User       │◀────│  (discord.py)│◀────│  (Local LLM) │
└─────────────┘     └──────┬───────┘     └──────────────┘
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
        ┌──────────┐ ┌──────────┐ ┌──────────┐
        │ ChromaDB │ │ SQLite   │ │ Persona  │
        │ (LTM)    │ │ (Rel.)   │ │ Manager  │
        └──────────┘ └──────────┘ └──────────┘
```

### Data Flow

```
User Message
  ↓
Short-term Memory (sliding window)
  ↓
Context Assembly:
  1. System Prompt (Persona + Tweaks + Scenario)
  2. Mood Context
  3. RAG Memories (from ChromaDB)
  4. Recent Chat
  5. Old Summaries
  ↓
Smart Context Manager (auto-trim to model limit)
  ↓
LM Studio → Response
  ↓
Store to Memory → Summarize if buffer full → Save to ChromaDB
  ↓
Detect Mood → Update Discord Status
```

---

## Project Structure

```
discord-chatbot/
├── main.py                  # Entry point
├── requirements.txt         # Python dependencies
├── .env.example             # Environment template
│
├── bot/                     # Discord bot cogs
│   ├── client.py            # PersonaBot client (extends discord.Bot)
│   ├── commands.py          # All slash commands (16 commands)
│   ├── events.py            # Message events, mood detection, multi-agent routing
│   ├── multi_agent.py       # MultiAgentSession manager
│   └── proactive.py         # ProactiveMessageScheduler
│
├── config/
│   └── settings.py          # Settings from .env with validation
│
├── llm/
│   └── lm_studio.py         # LM Studio client (OpenAI-compatible API)
│
├── memory/
│   ├── short_term.py        # Sliding window buffer with summarization
│   ├── long_term.py         # ChromaDB vector store (RAG)
│   ├── context_window.py    # Smart context assembly & auto-trim
│   └── relationships.py     # SQLite relationship tracker
│
├── mood/
│   ├── types.py             # MoodType enum, emoji/color mappings
│   └── detector.py          # LLM-based mood detection
│
├── persona/
│   └── manager.py           # Persona CRUD, tweaks, scenarios, export/import
│
├── scraper/
│   ├── wiki_scraper.py      # Text scraping from Wikipedia/Fandom
│   ├── image_scraper.py     # Image extraction from wiki pages
│   └── persona_builder.py   # LLM-based persona generation from scraped data
│
├── tests/                   # 54 unit tests
│   ├── test_mood.py
│   ├── test_multi_agent.py
│   ├── test_context_window.py
│   ├── test_persona_tweaks.py
│   ├── test_relationships.py
│   └── test_proactive.py
│
└── docs/                    # Implementation plans & specs
```

---

## Commands

### Core

| Command | Description |
|---|---|
| `/chat <message>` | Chat with the active persona |
| `/status` | Check bot, LM Studio, and ChromaDB health |
| `/help` | Show all commands |

### Persona

| Command | Description |
|---|---|
| `/persona_create <name> <prompt>` | Create a persona manually |
| `/persona_list` | List all personas |
| `/persona_switch <name>` | Switch active persona |
| `/character_learn <name\|url>` | Auto-learn a character from wiki |
| `/persona_export <name>` | Export persona to JSON |
| `/persona_import <json>` | Import persona from JSON |

### Mood & Behavior

| Command | Description |
|---|---|
| `/mood <set\|status> [mood]` | Set or view current mood |
| `/tweak <persona> <trait> <value> [intensity]` | Apply runtime trait tweak |
| `/untweak <persona>` | Clear all tweaks |
| `/scenario <persona> <set\|clear> [setting] [situation]` | Set story scenario |

### Multi-Agent & Social

| Command | Description |
|---|---|
| `/multi_agent <start\|stop\|status> [p1] [p2]` | Start multi-agent conversation |
| `/relationship <set\|list\|view> [user_id] [rel_type]` | Manage user relationships |

### Memory

| Command | Description |
|---|---|
| `/memory_clear` | Clear short-term chat history |

---

## Configuration

All settings go in `.env`:

| Variable | Default | Description |
|---|---|---|
| `DISCORD_TOKEN` | *(required)* | Discord bot token |
| `LM_STUDIO_URL` | `http://127.0.0.1:1234` | LM Studio server URL |
| `LM_STUDIO_MODEL` | *(empty)* | Model name (leave empty for auto-detect) |
| `LM_STUDIO_TIMEOUT` | `60` | Request timeout in seconds |
| `DEFAULT_PERSONA_NAME` | `Assistant` | Default persona name |
| `MAX_SHORT_TERM_MESSAGES` | `20` | Sliding window size |
| `CHROMA_DB_PATH` | `./chroma_db` | Long-term memory directory |
| `PROACTIVE_ENABLED` | `false` | Enable proactive DMs |
| `PROACTIVE_INTERVAL_HOURS` | `1` | Check interval for inactive users |
| `PROACTIVE_THRESHOLD_HOURS` | `24` | Hours before proactive DM |
| `RELATIONSHIP_DB_PATH` | `./data/relationships.db` | SQLite path |

---

## Testing

```bash
# Unit tests (54 tests, no LM Studio required)
python -m pytest tests/ -v

# Integration test (requires LM Studio running)
python integration_test.py
```

---

## Recommended Models

| Model | Size | Best For |
|---|---|---|
| `gemma-4-e4b-uncensored` | 4B | Fast, uncensored roleplay |
| `qwen3.5-4b` | 4B | Good balance of speed & quality |
| `Llama-3-8B-Instruct` | 8B | Higher quality, slower |

Models with more parameters produce better roleplay but need more VRAM and respond slower.

---

## Roadmap

- [ ] **Fase 4** — Image Generation (Stable Diffusion / ComfyUI)
- [ ] **Fase 4** — Voice Notes (XTTSv2 / RVC)
- [ ] **Fase 4** — Voice Channel real-time interaction
- [ ] **Fase 4** — Admin Dashboard Web UI

See [PRD](docs/) for full product requirements.

---

## License

MIT
