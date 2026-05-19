import logging

import discord
from discord import app_commands
from discord.ext import commands

from memory.short_term import ShortTermMemory
from memory.context_window import SmartContextManager
from config.settings import Settings
from scraper.wiki_scraper import WikiScraper
from mood.types import MoodType

logger = logging.getLogger(__name__)


class Commands(commands.Cog):
    """Slash commands untuk PersonaBot."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ──────────────────────────────────────────────────────────────────
    # CORE CHAT COMMANDS
    # ──────────────────────────────────────────────────────────────────

    @app_commands.command(name="chat", description="Chat dengan persona aktif")
    @app_commands.describe(message="Pesan yang ingin kamu sampaikan ke persona")
    async def chat(self, interaction: discord.Interaction, message: str):
        await interaction.response.defer(thinking=True)

        bot = self.bot

        if bot.lm_client is None:
            await interaction.followup.send("❌ LM Studio belum dikonfigurasi.")
            return

        # Dapatkan memory untuk channel ini
        channel_id = interaction.channel_id
        if channel_id not in bot.memory_store:
            mem = ShortTermMemory(
                max_messages=Settings.MAX_SHORT_TERM_MESSAGES,
                session_id=str(channel_id),
                summarize=True,
            )
            mem.set_lm_client(bot.lm_client)
            bot.memory_store[channel_id] = mem
        memory = bot.memory_store[channel_id]

        # Dapatkan persona aktif
        persona = bot.persona_manager.get_active()
        if persona is None:
            await interaction.followup.send("❌ Tidak ada persona aktif.")
            return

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

        # Kirim ke LM Studio
        response = bot.lm_client.chat(messages)

        if response is None:
            await interaction.followup.send(
                "❌ Gagal mendapatkan response dari LM Studio. "
                f"Pastikan LM Studio sedang berjalan di `{bot.lm_client.base_url}`."
            )
            return

        # Simpan ke short-term memory
        memory.add_user_message(message)
        memory.add_assistant_message(response)

        # Kirim balasan
        if len(response) > 1900:
            response = response[:1900] + "..."

        embed = discord.Embed(
            title=f"💬 {persona.name}",
            description=response,
            color=discord.Color.blue(),
        )
        embed.set_footer(text=f"Memory: {memory.count} pesan")
        await interaction.followup.send(embed=embed)

    # ──────────────────────────────────────────────────────────────────
    # PERSONA MANAGEMENT COMMANDS
    # ──────────────────────────────────────────────────────────────────

    @app_commands.command(name="persona_list", description="Lihat daftar persona yang tersedia")
    async def persona_list(self, interaction: discord.Interaction):
        personas = self.bot.persona_manager.list_personas()
        active = self.bot.persona_manager.get_active()

        if not personas:
            await interaction.response.send_message("📭 Belum ada persona.", ephemeral=True)
            return

        lines = []
        for p in personas:
            marker = "✅ **ACTIVE**" if active and p.name == active.name else "⬜"
            lines.append(f"{marker} **{p.name}** — {p.description or 'Tidak ada deskripsi'}")

        embed = discord.Embed(
            title="📋 Daftar Persona",
            description="\n".join(lines),
            color=discord.Color.purple(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=False)

    @app_commands.command(name="persona_create", description="Buat persona baru secara manual")
    @app_commands.describe(
        name="Nama persona",
        prompt="System prompt / deskripsi karakter",
        description="Deskripsi singkat (opsional)",
    )
    async def persona_create(
        self,
        interaction: discord.Interaction,
        name: str,
        prompt: str,
        description: str = "",
    ):
        self.bot.persona_manager.create_persona(
            name=name,
            system_prompt=prompt,
            description=description or prompt[:50],
        )
        embed = discord.Embed(
            title="✅ Persona Dibuat",
            description=f"**{name}** berhasil dibuat!",
            color=discord.Color.green(),
        )
        embed.add_field(name="Prompt", value=prompt[:200], inline=False)
        if description:
            embed.add_field(name="Deskripsi", value=description, inline=False)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="persona_switch", description="Ganti ke persona lain")
    @app_commands.describe(name="Nama persona yang ingin diaktifkan")
    async def persona_switch(self, interaction: discord.Interaction, name: str):
        success = self.bot.persona_manager.set_active(name)
        if success:
            persona = self.bot.persona_manager.get_active()
            embed = discord.Embed(
                title="🔄 Persona Diaktifkan",
                description=f"Sekarang menggunakan **{persona.name}**",
                color=discord.Color.green(),
            )
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message(
                f"❌ Persona `{name}` tidak ditemukan.", ephemeral=True
            )

    @app_commands.command(name="character_learn", description="Belajar karakter baru dari nama atau URL wiki")
    @app_commands.describe(
        character="Nama karakter atau URL wiki",
        auto_build="Jalankan auto-build persona dengan LLM (opsional, default: yes)",
    )
    async def character_learn(
        self,
        interaction: discord.Interaction,
        character: str,
        auto_build: bool = True,
    ):
        bot = self.bot

        # Scraping
        scraper = WikiScraper()
        scraped = scraper.scrape(character)
        if scraped is None:
            await interaction.response.send_message(
                "❌ Gagal mengambil data dari sumber. Pastikan URL valid atau nama karakter diketahui.",
                ephemeral=True,
            )
            return

        logger.info(f"Scraped data for '{scraped['raw_query']}' ({len(scraped['content'])} chars)")

        # Build persona dengan LLM
        persona = None
        if auto_build:
            persona = self.bot.persona_manager.build_persona_from_data(
                character_name=scraped["raw_query"],
                scraped_content=scraped["content"],
                source_url=scraped["source_url"],
            )

        embed = discord.Embed(
            title="📚 Karakter Dipelajari",
            description=f"**{scraped['raw_query']}:**\n\nSumber: `{scraped['source_url']}`",
            color=discord.Color.green(),
        )
        if persona:
            embed.add_field(
                name="Auto-Built Persona",
                description="✅ Ya — LLM telah membuat system prompt untuk karakter ini",
                inline=False,
            )
            embed.add_field(
                name="System Prompt Preview",
                value=persona.system_prompt[:200],
                inline=False,
            )
        else:
            embed.add_field(
                name="Auto-Built Persona",
                description="❌ Tidak — persona manual",
                inline=False,
            )

        await interaction.response.send_message(embed=embed)

    # ──────────────────────────────────────────────────────────────────
    # EXPORT / IMPORT PERSONA
    # ──────────────────────────────────────────────────────────────────

    @app_commands.command(name="persona_export", description="Export persona ke JSON")
    @app_commands.describe(name="Nama persona yang akan diexport")
    async def persona_export(self, interaction: discord.Interaction, name: str):
        json_str = self.bot.persona_manager.export_persona(name)
        if json_str is None:
            await interaction.response.send_message(
                f"❌ Persona '{name}' tidak ditemukan.",
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            f"✅ Persona '{name}' diexport! Copy output di bawah ini:\n```\n{json_str}\n```"
        )

    @app_commands.command(name="persona_import", description="Import persona dari JSON")
    @app_commands.describe(
        json="JSON persona (format: {\"name\": \"...\", \"system_prompt\": \"...\"})",
    )
    async def persona_import(
        self,
        interaction: discord.Interaction,
        json: str,
    ):
        persona = self.bot.persona_manager.import_persona(json)
        if persona is None:
            await interaction.response.send_message(
                "❌ Gagal import persona. Pastikan format JSON valid.",
                ephemeral=True,
            )
            return

        embed = discord.Embed(
            title="✅ Persona Diimport",
            description=f"**{persona.name}** berhasil diimport!",
            color=discord.Color.green(),
        )
        embed.add_field(name="System Prompt", value=persona.system_prompt[:200], inline=False)
        await interaction.response.send_message(embed=embed)

    # ──────────────────────────────────────────────────────────────────
    # MEMORY COMMANDS
    # ──────────────────────────────────────────────────────────────────

    @app_commands.command(name="memory_clear", description="Hapus memori jangka pendek (chat history)")
    async def memory_clear(self, interaction: discord.Interaction):
        channel_id = interaction.channel_id
        if channel_id in self.bot.memory_store:
            self.bot.memory_store[channel_id].clear()
            await interaction.response.send_message("🗑️ Memori chat dibersihkan!")
        else:
            await interaction.response.send_message("📭 Tidak ada memori untuk dibersihkan.")

    # ──────────────────────────────────────────────────────────────────
    # MOOD COMMANDS
    # ──────────────────────────────────────────────────────────────────

    @app_commands.command(name="mood", description="Set atau lihat mood persona")
    @app_commands.describe(
        action="Action: 'set' atau 'status'",
        mood="Nama mood (happy, neutral, sad, angry, playful, embarrassed)",
    )
    @app_commands.choices(
        action=[
            app_commands.Choice(name="Set Mood", value="set"),
            app_commands.Choice(name="View Status", value="status"),
        ],
        mood=[
            app_commands.Choice(name="😊 Happy", value="happy"),
            app_commands.Choice(name="😐 Neutral", value="neutral"),
            app_commands.Choice(name="😢 Sad", value="sad"),
            app_commands.Choice(name="😡 Angry", value="angry"),
            app_commands.Choice(name="😏 Playful", value="playful"),
            app_commands.Choice(name="😳 Embarrassed", value="embarrassed"),
        ],
    )
    async def mood(self, interaction: discord.Interaction, action: str, mood: str = "neutral"):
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
    @app_commands.choices(
        action=[
            app_commands.Choice(name="Start Session", value="start"),
            app_commands.Choice(name="Stop Session", value="stop"),
            app_commands.Choice(name="View Status", value="status"),
        ],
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

        system_content = f"{persona.get_full_system_prompt()}\n\n{mood_state.to_prompt()}"
        messages = [{"role": "system", "content": system_content}]
        messages.extend(memory.get_context())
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
        else:
            session.advance_turn()
            if not session.is_active():
                session.stop()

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
    @app_commands.choices(
        action=[
            app_commands.Choice(name="Set Scenario", value="set"),
            app_commands.Choice(name="Clear Scenario", value="clear"),
        ],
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
        action=[
            app_commands.Choice(name="Set Relationship", value="set"),
            app_commands.Choice(name="List All", value="list"),
            app_commands.Choice(name="View User", value="view"),
        ],
        rel_type=[
            app_commands.Choice(name="Stranger", value="stranger"),
            app_commands.Choice(name="Acquaintance", value="acquaintance"),
            app_commands.Choice(name="Friend", value="friend"),
            app_commands.Choice(name="Best Friend", value="best_friend"),
            app_commands.Choice(name="Rival", value="rival"),
            app_commands.Choice(name="Enemy", value="enemy"),
        ],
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

    def _get_relationship_manager(self):
        """Get shared relationship manager from events cog."""
        events_cog = self.bot.get_cog("Events")
        if events_cog:
            return events_cog._get_relationship_manager()
        from memory.relationships import RelationshipManager
        return RelationshipManager()

    # ──────────────────────────────────────────────────────────────────
    # STATUS & HELP
    # ──────────────────────────────────────────────────────────────────

    @app_commands.command(name="status", description="Cek status koneksi bot")
    async def status(self, interaction: discord.Interaction):
        bot = self.bot

        # Cek LM Studio
        lm_ok = False
        lm_msg = "❌ Tidak terkoneksi"
        if bot.lm_client is not None:
            lm_ok = bot.lm_client.health_check()
            lm_msg = f"✅ Online (`{bot.lm_client.base_url}`)" if lm_ok else "❌ Tidak reachable"

        # Cek ChromaDB
        chroma_ok = False
        chroma_msg = "❌ Tidak terkoneksi"
        if bot.ltm_client is not None:
            chroma_ok = bot.ltm_client.health_check()
            chroma_msg = f"✅ Online ({bot.ltm_client.persist_directory})" if chroma_ok else "❌ Tidak reachable"

        # Cek persona
        persona = bot.persona_manager.get_active()
        persona_msg = f"✅ **{persona.name}**" if persona else "❌ Tidak ada persona"

        # Cek memory
        total_memory = sum(m.count for m in bot.memory_store.values())
        ltm_count = bot.ltm_client.total_count()
        memory_msg = f"📝 {total_memory} pesan (ST) | {ltm_count} ringkasan (LT) | {len(bot.memory_store)} channel"

        embed = discord.Embed(
            title="📊 Status PersonaBot",
            color=discord.Color.blue(),
        )
        embed.add_field(name="🤖 Discord Bot", value=f"✅ Online sebagai `{bot.user}`", inline=False)
        embed.add_field(name="🖥️ LM Studio", value=lm_msg, inline=False)
        embed.add_field(name="📦 ChromaDB", value=chroma_msg, inline=False)
        embed.add_field(name="🎭 Persona Aktif", value=persona_msg, inline=False)
        embed.add_field(name="🧠 Memory", value=memory_msg, inline=False)

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="help", description="Tampilkan bantuan dan daftar command")
    async def help_cmd(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="📖 PersonaBot — Bantuan",
            description="Bot AI Roleplay dengan integrasi LM Studio lokal & Memory System.",
            color=discord.Color.gold(),
        )
        embed.add_field(
            name="💬 `/chat <message>`",
            value="Chat dengan persona yang sedang aktif",
            inline=False,
        )
        embed.add_field(
            name="📚 `/character_learn <name|url>`",
            value="Belajar karakter baru dari nama atau URL wiki (MVP Fase 2)",
            inline=False,
        )
        embed.add_field(
            name="📋 `/persona_list`",
            value="Lihat daftar persona yang tersedia",
            inline=False,
        )
        embed.add_field(
            name="➕ `/persona_create <name> <prompt>`",
            value="Buat persona baru secara manual",
            inline=False,
        )
        embed.add_field(
            name="🔄 `/persona_switch <name>`",
            value="Ganti ke persona lain",
            inline=False,
        )
        embed.add_field(
            name="📤 `/persona_export <name>`",
            value="Export persona ke JSON",
            inline=False,
        )
        embed.add_field(
            name="📥 `/persona_import <json>`",
            value="Import persona dari JSON (paste JSON)",
            inline=False,
        )
        embed.add_field(
            name="🗑️ `/memory_clear`",
            value="Hapus memori chat sementara",
            inline=False,
        )
        embed.add_field(
            name="😊 `/mood <set|status> [mood]`",
            value="Set atau lihat mood persona saat ini",
            inline=False,
        )
        embed.add_field(
            name="📊 `/status`",
            value="Cek status koneksi bot, LM Studio, & ChromaDB",
            inline=False,
        )
        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Commands(bot))
    logger.info("Commands cog loaded")
