# PersonaBot — Tutorial Penggunaan

Bot Discord AI Roleplay yang berjalan 100% lokal menggunakan LM Studio. Punya ingatan jangka panjang, mood dinamis, multi-agent chat, dan bisa belajar karakter baru dari internet.

---

## Daftar Isi

1. [Setup Awal](#1-setup-awal)
2. [Menjalankan Bot](#2-menjalankan-bot)
3. [Membuat & Mengelola Persona](#3-membuat--mengelola-persona)
4. [Chat dengan Persona](#4-chat-dengan-persona)
5. [Belajar Karakter Otomatis](#5-belajar-karakter-otomatis)
6. [Mood System](#6-mood-system)
7. [Tweak & Scenario](#7-tweak--scenario)
8. [Multi-Agent Chat](#8-multi-agent-chat)
9. [Relationship Tracking](#9-relationship-tracking)
10. [Proactive Messaging](#10-proactive-messaging)
11. [Export / Import Persona](#11-export--import-persona)
12. [Tips & Troubleshooting](#12-tips--troubleshooting)

---

## 1. Setup Awal

### 1.1 Install Dependencies

```bash
pip install -r requirements.txt
```

### 1.2 Buat Discord Bot

1. Buka [Discord Developer Portal](https://discord.com/developers/applications)
2. Klik **New Application** → beri nama (misal: `PersonaBot`)
3. Masuk ke tab **Bot** → **Add Bot**
4. Copy **Token** bot
5. Di tab **OAuth2 → URL Generator**, centang:
   - Scopes: `bot`, `applications.commands`
   - Bot Permissions: `Send Messages`, `Embed Links`, `Read Message History`, `Use Slash Commands`
6. Copy URL yang dihasilkan dan buka di browser untuk invite bot ke server kamu

### 1.3 Setup LM Studio

1. Download & install [LM Studio](https://lmstudio.ai/)
2. Download model roleplay/uncensored (misal: `gemma-4-e4b-uncensored`, `qwen3.5-4b`, dll)
3. Start local server (biasanya di `http://127.0.0.1:1234`)
4. Pastikan model sudah di-load

### 1.4 Konfigurasi `.env`

Copy `.env.example` jadi `.env` dan isi:

```env
# Discord Bot Token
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

# Proactive Messaging (opsional)
PROACTIVE_ENABLED=false
PROACTIVE_INTERVAL_HOURS=1
PROACTIVE_THRESHOLD_HOURS=24

# Relationship Database
RELATIONSHIP_DB_PATH=./data/relationships.db
```

---

## 2. Menjalankan Bot

```bash
python main.py
```

Bot akan:
- Koneksi ke Discord
- Cek koneksi LM Studio
- Inisialisasi ChromaDB (memory jangka panjang)
- Start proactive scheduler (jika di-enable)

Cek status dengan command `/status` di Discord.

---

## 3. Membuat & Mengelola Persona

### Buat Persona Manual

```
/persona_create name: Naruto prompt: Kamu adalah Naruto Uzumaki, ninja dari Konohagakure. Ceria, pantang menyerah, selalu berteriak 'Dattebayo!' di akhir kalimat. Mimpimu menjadi Hokage.
```

### Lihat Daftar Persona

```
/persona_list
```

### Ganti Persona Aktif

```
/persona_switch name: Naruto
```

Persona yang aktif akan merespons semua `/chat` di channel tersebut.

---

## 4. Chat dengan Persona

```
/chat message: Halo Naruto! Apa kabar?
```

Bot akan:
1. Cari memori lama yang relevan (RAG dari ChromaDB)
2. Rakit context: System Prompt + Mood + RAG + Recent Chat + Old Summaries
3. Kirim ke LM Studio
4. Simpan percakapan ke short-term memory
5. Jika buffer penuh → ringkas → simpan ke ChromaDB

### Hapus Memory Chat

```
/memory_clear
```

Ini hanya menghapus short-term memory (chat history di channel). Long-term memory di ChromaDB tetap ada.

---

## 5. Belajar Karakter Otomatis

Bot bisa otomatis scrape data dari Wikipedia/Fandom Wiki dan build persona pakai LLM.

```
/character_learn character: Naruto
```

Atau pakai URL langsung:

```
/character_learn character: https://naruto.fandom.com/wiki/Naruto_Uzumaki
```

Bot akan:
1. Scrape teks dari halaman wiki
2. Kirim ke LLM untuk diolah jadi system prompt persona
3. Buat persona baru dan aktifkan

---

## 6. Mood System

Persona punya 6 mood yang mempengaruhi gaya bicara:

| Mood | Emoji | Pengaruh |
|------|-------|----------|
| Happy | 😊 | Ceria, positif, ramah |
| Neutral | 😐 | Normal, seimbang |
| Sad | 😢 | Sedih, melankolis, pelan |
| Angry | 😡 | Marah, tajam, defensif |
| Playful | 😏 | Genit, bercanda, teasing |
| Embarrassed | 😳 | Malu, gugup, terbata-bata |

### Set Mood Manual

```
/mood action: Set Mood mood: 😊 Happy
```

### Lihat Mood Saat Ini

```
/mood action: View Status
```

Mood juga bisa terdeteksi otomatis dari percakapan (LLM-based). Status Discord bot akan berubah sesuai mood.

---

## 7. Tweak & Scenario

### Tweak — Ubah Trait Persona Sementara

Cocok untuk mengubah sifat persona tanpa rebuild dari awal.

```
/tweak persona: Naruto trait: personality value: more_serious intensity: 7
```

Trait yang bisa di-tweak:
- `personality` — misal: `more_aggressive`, `more_serious`, `more_shy`
- `speech_style` — misal: `more_formal`, `more_casual`, `more_poetic`
- `mood_bias` — misal: `towards_happy`, `towards_angry`

Intensity: 1-10 (semakin tinggi, semakin kuat efeknya)

### Hapus Semua Tweak

```
/untweak persona: Naruto
```

### Scenario — Set Setting Adegan

Inject konteks cerita ke roleplay.

```
/scenario persona: Naruto action: Set Scenario setting: haunted_hospital situation: Kamu terbangun di rumah sakit tua dan melihat bayangan misterius
```

### Hapus Scenario

```
/scenario persona: Naruto action: Clear Scenario
```

---

## 8. Multi-Agent Chat

Dua persona bisa ngobrol satu sama lain secara otomatis.

### Mulai Session

```
/multi_agent action: Start Session persona1: Naruto persona2: Sasuke max_turns: 10
```

Bot akan:
1. Giliran Naruto bicara
2. Otomatis Sasuke merespons
3. Bergantian sampai `max_turns` tercapai

### Cek Status

```
/multi_agent action: View Status
```

### Hentikan Session

```
/multi_agent action: Stop Session
```

---

## 9. Relationship Tracking

Bot menyimpan relasi berbeda untuk setiap user.

### Set Relasi

```
/relationship action: Set Relationship user_id: 123456789 rel_type: Friend
```

Tipe relasi:
| Tipe | Deskripsi |
|------|-----------|
| `stranger` | Orang asing, belum kenal |
| `acquaintance` | Pernah bertemu beberapa kali |
| `friend` | Teman, bicara hangat & santai |
| `best_friend` | Sahabat, sangat terbuka & akrab |
| `rival` | Saingan, kompetitif & sedikit konfrontatif |
| `enemy` | Musuh, dingin & bermusuhan |

### Lihat Semua Relasi

```
/relationship action: List All
```

### Lihat Detail User

```
/relationship action: View User user_id: 123456789
```

Relasi otomatis dimasukkan ke context prompt, jadi bot bersikap berbeda ke tiap user.

---

## 10. Proactive Messaging

Bot bisa mengirim pesan DM duluan kalau user sudah lama tidak aktif (fitur "kangen").

### Aktifkan

Di `.env`:
```env
PROACTIVE_ENABLED=true
PROACTIVE_INTERVAL_HOURS=1
PROACTIVE_THRESHOLD_HOURS=24
```

- `PROACTIVE_INTERVAL_HOURS` — berapa sering bot cek user inactive
- `PROACTIVE_THRESHOLD_HOURS` — berapa jam user tidak aktif sebelum bot mengirim pesan

Bot otomatis track aktivitas user saat ada interaksi di channel. Pesan proactive dipilih secara variasi dari daftar pesan yang tersedia.

---

## 11. Export / Import Persona

### Export

```
/persona_export name: Naruto
```

Output JSON yang bisa di-copy dan dibagikan:
```json
{"name": "Naruto", "system_prompt": "Kamu adalah Naruto Uzumaki...", "description": "..."}
```

### Import

```
/persona_import json: {"name": "Sasuke", "system_prompt": "Kamu adalah Sasuke Uchiha..."}
```

Paste JSON langsung di command.

---

## 12. Tips & Troubleshooting

### LM Studio Tidak Terhubung
- Pastikan LM Studio running dan model sudah di-load
- Cek URL di `.env` sesuai (default: `http://127.0.0.1:1234`)
- Test manual: buka browser → `http://127.0.0.1:1234/v1/models`

### Response Lama
- Model besar butuh waktu lebih lama. Gunakan model 4B-8B untuk respons cepat
- Naikkan `LM_STUDIO_TIMEOUT` di `.env` jika sering timeout

### Memory Penuh
- Short-term memory otomatis di-ringkas dan disimpan ke ChromaDB
- Untuk reset total: hapus folder `chroma_db/` dan restart bot

### Bot Tidak Muncul di Server
- Pastikan bot sudah di-invite dengan scope `applications.commands`
- Jalankan `/help` untuk cek apakah slash commands sudah terdaftar

### Multi-Agent Tidak Jalan
- Pastikan kedua persona sudah dibuat (`/persona_list`)
- Bot butuh LM Studio yang stabil karena akan generate banyak response berturut-turut

### Proactive Message Tidak Terkirim
- Cek `PROACTIVE_ENABLED=true` di `.env`
- Bot perlu track aktivitas user dulu — user harus pernah berinteraksi di channel
- Bot butuh permission `Send Messages` di DM

---

## Daftar Command Lengkap

| Command | Fungsi |
|---------|--------|
| `/chat <message>` | Chat dengan persona aktif |
| `/persona_list` | Lihat semua persona |
| `/persona_create <name> <prompt>` | Buat persona baru |
| `/persona_switch <name>` | Ganti persona aktif |
| `/character_learn <name\|url>` | Belajar karakter dari wiki |
| `/persona_export <name>` | Export persona ke JSON |
| `/persona_import <json>` | Import persona dari JSON |
| `/memory_clear` | Hapus chat history |
| `/mood <set\|status> [mood]` | Set/lihat mood |
| `/tweak <persona> <trait> <value> [intensity]` | Ubah trait persona |
| `/untweak <persona>` | Hapus semua tweak |
| `/scenario <persona> <set\|clear> [setting] [situation]` | Set/clear scenario |
| `/multi_agent <start\|stop\|status> [persona1] [persona2]` | Multi-agent chat |
| `/relationship <set\|list\|view> [user_id] [rel_type]` | Kelola relasi user |
| `/status` | Cek status bot |
| `/help` | Tampilkan bantuan |
