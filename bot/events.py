import logging

import discord
from discord.ext import commands

from memory.short_term import ShortTermMemory
from memory.context_window import SmartContextManager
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
            system_content = f"{persona.get_full_system_prompt()}\n\n{mood_prompt}"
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
