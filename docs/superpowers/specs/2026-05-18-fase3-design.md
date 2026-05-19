# Fase 3 Design Spec — PersonaBot

## Overview

Fase 3 menambahkan 7 fitur baru ke PersonaBot: Dynamic Mood & Status, Multi-Agent Group Chat, Proactive Messaging, Smart Context Window, Runtime Persona Tweaks, User Relationship Tracking, dan Scenario/Story Mode.

Semua fitur berjalan secara lokal (LM Studio + SQLite) tanpa external API.

---

## 1. Dynamic Mood & Status

### Konsep
Bot memiliki 6 mood yang berubah berdasarkan konten chat (auto-detect via LLM) dan bisa di-override manual oleh user. Mood mempengaruhi gaya bicara, status Discord, emoji response, dan warna embed.

### Mood Categories
| Mood | Emoji | Warna Embed | Status Discord |
|------|-------|-------------|----------------|
| Happy | 😊 | Green | "😊 Having a great day!" |
| Neutral | 😐 | Blue | "😐 Roleplay Mode" |
| Sad | 😢 | Dark Blue | "😢 Feeling down..." |
| Angry | 😡 | Red | "😡 Don't bother me" |
| Playful | 😏 | Orange | "😏 Feeling mischievous" |
| Embarrassed | 😳 | Pink | "😳 Blushing..." |

### Arsitektur
- **File baru:** `mood/detector.py` — LLM-based mood detection
- **File baru:** `mood/types.py` — Mood enum, config, color mapping
- **Update:** `bot/events.py` — inject mood ke prompt, update Discord status
- **Update:** `bot/commands.py` — `/mood set <mood>`, `/mood status`
- **Update:** `bot/client.py` — store current mood state per channel

### Data Flow
```
User Message
  → LLM detect mood dari message + context
  → Update mood state (per channel)
  → Inject mood descriptor ke system prompt
  → Update Discord activity status
  → Generate response dengan mood-aware style
  → Response embed pakai mood color + emoji
```

### Mood Detection Prompt
LLM mendapat instruction: "Dari percakapan ini, tentukan mood karakter. Pilih: happy, neutral, sad, angry, playful, embarrassed. Berikan alasan singkat."

### Manual Override
Command `/mood set <mood>` — langsung set mood tanpa LLM detection.

### Mood Persistence
Mood disimpan di memory (in-memory, per channel). Reset saat bot restart.

---

## 2. Multi-Agent Group Chat

### Konsep
User memulai dialog antara 2 persona berbeda di channel yang sama. Bot otomatis bergantian respond sesuai persona masing-masing. User bisa interject kapan saja.

### Arsitektur
- **File baru:** `bot/multi_agent.py` — MultiAgentSession manager
- **Update:** `bot/commands.py` — `/multi_agent start <p1> <p2>`, `/multi_agent stop`, `/multi_agent status`
- **Update:** `bot/events.py` — detect multi-agent session, route response

### Data Flow
```
/multi_agent start <persona1> <persona2>
  → Create MultiAgentSession
  → Persona1 respond dulu (auto-trigger)
  → Persona2 respond (auto-trigger)
  → Loop: bergantian respond
  → User bisa interject kapan saja
  → /multi_agent stop → hapus session
```

### MultiAgentSession
```python
class MultiAgentSession:
    channel_id: int
    personas: list[Persona]
    active: bool
    turn_index: int  # persona mana yang giliran berikutnya
    max_turns: int = 10  # default max 10 turn per sesi
```

### Constraints
- Max 2 persona per session
- Max 10 turns (bisa di-override)
- User interject tidak dihitung sebagai turn
- Setiap persona pakai memory terpisah

---

## 3. Proactive Messaging

### Konsep
Jika user tidak chat selama 24 jam, bot otomatis kirim pesan DM. Max 1x per 24 jam per user.

### Arsitektur
- **File baru:** `bot/proactive.py` — ProactiveMessageScheduler
- **Update:** `main.py` — start scheduler saat bot ready
- **Update:** `bot/client.py` — track last_message_time per user

### Data Flow
```
Bot starts
  → Load last_message_time per user dari SQLite
  → Background task: cek setiap 1 jam
  → Jika (now - last_message_time) > 24 jam:
    → Cek apakah sudah pernah proactive hari ini
    → Jika belum: kirim DM ke user
    → Update last_proactive_time
```

### Proactive Message Template
LLM generate pesan berdasarkan persona + relationship + mood:
*"Hei {user}, udah lama ga ngobrol. Kangin nih..."*

### Storage
- SQLite: `user_activity` table — `user_id`, `last_message_time`, `last_proactive_time`

---

## 4. Smart Context Window Management

### Konsep
Prompt assembly pakai prioritas bertingkat. Auto-detect context limit dari model di LM Studio.

### Priority Levels
1. **System Prompt** — persona + mood + scenario (selalu included)
2. **Relevant RAG** — top 3 memories dari ChromaDB
3. **Recent Chat** — last N messages dari short-term memory
4. **Old Chat Summaries** — ringkasan dari ChromaDB

### Arsitektur
- **File baru:** `memory/context_window.py` — SmartContextManager
- **Update:** `llm/lm_studio.py` — `get_model_context_limit()` method
- **Update:** `bot/events.py` — pakai SmartContextManager untuk assembly
- **Update:** `bot/commands.py` — sama

### Context Assembly Algorithm
```python
def assemble_prompt(system, rag, recent, old_summaries, model_limit):
    # 1. System prompt (always included)
    prompt = system
    
    # 2. RAG memories
    prompt += rag
    
    # 3. Recent chat (fit if space)
    remaining = model_limit - len(prompt)
    if len(recent) <= remaining:
        prompt += recent
    else:
        # Trim recent messages dari yang terlama
        prompt += trim_to_fit(recent, remaining)
    
    # 4. Old summaries (fill remaining space)
    remaining = model_limit - len(prompt)
    if remaining > 0:
        prompt += trim_to_fit(old_summaries, remaining)
    
    return prompt
```

### Model Context Detection
`LMStudioClient.get_model_context_limit()` — query LM Studio `/v1/models` endpoint untuk dapat `context_length` dari model info. Fallback ke 4096 jika tidak tersedia.

---

## 5. Runtime Persona Tweaks

### Konsep
User bisa ubah trait persona saat roleplay berjalan. Tweak bersifat temporary (reset saat bot restart atau persona switch).

### Arsitektur
- **Update:** `persona/manager.py` — `apply_tweak()`, `clear_tweaks()`
- **Update:** `bot/commands.py` — `/tweak <persona> <trait> <value>`, `/untweak <persona>`

### Tweak Format
```
/tweak Naruto personality more_aggressive 7
/tweak Naruto speech_style more_formal 5
/tweak Naruto mood_bias happy 3
```

### Tweak Application
Tweak di-inject ke system prompt sebagai tambahan:
```
{original_system_prompt}

[Current Tweaks]
- Personality: lebih agresif (intensity: 7/10)
- Speech style: lebih formal (intensity: 5/10)
```

### Tweak State
Disimpan di Persona object sebagai `self.tweaks: list[Tweak]`. Clear saat persona di-switch atau bot restart.

---

## 6. User Relationship Tracking

### Konsep
Bot simpan relasi tiap user. Auto-detect via LLM dari interaksi + manual override command.

### Arsitektur
- **File baru:** `memory/relationships.py` — RelationshipManager (SQLite)
- **Update:** `bot/events.py` — auto-detect relationship setelah response
- **Update:** `bot/commands.py` — `/relationship set <@user> <type>`, `/relationship list`

### Relationship Types
| Type | Description |
|------|-------------|
| stranger | Baru pertama kali chat |
| acquaintance | Pernah chat beberapa kali |
| friend | Sering chat, tone positif |
| best_friend | Sangat sering chat, akrab |
| rival | Sering debat/ngejek |
| enemy | Tone negatif konsisten |

### SQLite Schema
```sql
CREATE TABLE relationships (
    user_id TEXT PRIMARY KEY,
    username TEXT,
    relationship_type TEXT DEFAULT 'stranger',
    interaction_count INTEGER DEFAULT 0,
    last_interaction TIMESTAMP,
    notes TEXT  -- LLM-generated notes tentang user ini
);
```

### Auto-Detection Flow
```
Setelah bot respond:
  → LLM analyze: user message + bot response
  → Tentukan: relationship change? notes update?
  → Update SQLite
```

### Manual Override
`/relationship set @user "rival"` — langsung set tanpa LLM.

### Relationship Injection
Di system prompt:
```
User {username} adalah {relationship_type} kamu.
Catatan: {notes}
```

---

## 7. Scenario / Story Mode

### Konsep
User inject setting adegan ke persona tertentu untuk roleplay. Scenario per-persona, bukan per-channel.

### Arsitektur
- **Update:** `persona/manager.py` — `set_scenario()`, `clear_scenario()`
- **Update:** `bot/commands.py` — `/scenario <persona> <setting> <situation>`, `/scenario clear <persona>`

### Scenario Format
```
/scenario Naruto "haunted hospital" "Kamu terbangun di rumah sakit tua dan melihat bayangan"
```

### Scenario Injection
Di system prompt:
```
{original_system_prompt}

[Current Scenario]
Setting: {setting}
Situation: {situation}
```

### Scenario State
Disimpan di Persona object sebagai `self.scenario: Optional[Scenario]`. Clear saat persona di-switch.

---

## File Structure (After Fase 3)

```
discord-chatbot/
├── bot/
│   ├── __init__.py
│   ├── client.py          ← UPDATED: mood state, relationship tracking, proactive hooks
│   ├── commands.py        ← UPDATED: +10 new commands
│   ├── events.py          ← UPDATED: mood, multi-agent, relationship, context window
│   ├── multi_agent.py     ← NEW
│   └── proactive.py       ← NEW
├── config/
│   └── settings.py        ← UPDATED: +new env vars
├── llm/
│   └── lm_studio.py       ← UPDATED: get_model_context_limit()
├── memory/
│   ├── __init__.py
│   ├── short_term.py
│   ├── long_term.py
│   ├── context_window.py  ← NEW
│   └── relationships.py   ← NEW
├── mood/
│   ├── __init__.py        ← NEW
│   ├── detector.py        ← NEW
│   └── types.py           ← NEW
├── persona/
│   └── manager.py         ← UPDATED: tweaks, scenarios
├── scraper/
│   └── ...                ← unchanged
└── main.py                ← UPDATED: start proactive scheduler
```

---

## New Commands

| Command | Description |
|---------|-------------|
| `/mood set <mood>` | Set mood manual |
| `/mood status` | Lihat mood saat ini |
| `/multi_agent start <p1> <p2>` | Mulai multi-agent chat |
| `/multi_agent stop` | Hentikan multi-agent |
| `/multi_agent status` | Status multi-agent session |
| `/tweak <persona> <trait> <value>` | Runtime tweak persona |
| `/untweak <persona>` | Clear semua tweak |
| `/relationship set <@user> <type>` | Set relasi manual |
| `/relationship list` | Lihat semua relasi |
| `/scenario <persona> <setting> <situation>` | Set scenario |
| `/scenario clear <persona>` | Clear scenario |

---

## Dependencies

Tidak ada dependency baru. Semua fitur pakai library yang sudah ada:
- `discord.py` — activity status, DM, embeds
- `openai` (LM Studio) — mood detection, relationship detection, proactive message generation
- `chromadb` — existing long-term memory
- `sqlite3` (built-in Python) — relationships table

---

## Error Handling

- **LM Studio offline:** Mood/relationship detection skip, fallback ke neutral/stranger
- **ChromaDB offline:** Smart context window fallback ke recent chat only
- **SQLite error:** Relationship tracking skip, log warning
- **Multi-agent error:** Session auto-stop, notify user
- **Proactive message fail:** Log error, retry next cycle
