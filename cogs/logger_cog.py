import discord
from discord.ext import commands
from datetime import datetime
import os
import asyncio

from utils.db import insert_log

LOG_CHANNEL_ID = int(os.getenv("LOG_CHANNEL_ID", 0))

COLOR = {
    "delete":  discord.Color.red(),
    "edit":    discord.Color.yellow(),
    "join":    discord.Color.green(),
    "leave":   discord.Color.orange(),
    "voice":   discord.Color.blurple(),
    "mod":     discord.Color.dark_red(),
    "role":    discord.Color.purple(),
    "channel": discord.Color.teal(),
    "server":  discord.Color.dark_gold(),
    "audit":   discord.Color.dark_gray(),
    "thread":  discord.Color.from_rgb(100, 180, 255),
    "reaction":discord.Color.from_rgb(255, 180, 50),
    "emoji":   discord.Color.from_rgb(255, 220, 80),
    "stage":   discord.Color.from_rgb(80, 200, 180),
    "schedule":discord.Color.from_rgb(150, 100, 255),
    "integration": discord.Color.from_rgb(120, 120, 200),
    "webhook": discord.Color.from_rgb(180, 100, 255),
}

EVENT_LABELS = {
    "message_delete":           "🗑️ Mensagem deletada",
    "message_edit":             "✏️ Mensagem editada",
    "bulk_delete":              "🗑️ Purge de mensagens",
    "member_join":              "✅ Membro entrou",
    "member_remove":            "❌ Membro saiu",
    "member_update":            "🔄 Membro atualizado",
    "member_timeout":           "⏱️ Membro com timeout",
    "voice_join":               "🎙️ Entrou na voz",
    "voice_leave":              "🔇 Saiu da voz",
    "voice_move":               "↔️ Movido na voz",
    "voice_mute":               "🔕 Mute na voz",
    "voice_deafen":             "🔇 Deaf na voz",
    "member_ban":               "🔨 Ban",
    "member_unban":             "🔓 Unban",
    "role_create":              "➕ Role criada",
    "role_delete":              "➖ Role deletada",
    "role_update":              "✏️ Role editada",
    "channel_create":           "➕ Canal criado",
    "channel_delete":           "➖ Canal deletado",
    "channel_update":           "✏️ Canal editado",
    "thread_create":            "🧵 Thread criada",
    "thread_delete":            "🧵 Thread deletada",
    "thread_update":            "🧵 Thread editada",
    "thread_member_join":       "🧵 Entrou na thread",
    "thread_member_remove":     "🧵 Saiu da thread",
    "reaction_add":             "👍 Reação adicionada",
    "reaction_remove":          "👍 Reação removida",
    "reaction_clear":           "🧹 Reações limpas",
    "emoji_create":             "😀 Emoji criado",
    "emoji_delete":             "😀 Emoji deletado",
    "emoji_update":             "😀 Emoji editado",
    "sticker_create":           "🎨 Sticker criado",
    "sticker_delete":           "🎨 Sticker deletado",
    "guild_update":             "⚙️ Servidor atualizado",
    "invite_create":            "🔗 Invite criado",
    "invite_delete":            "🔗 Invite deletado",
    "stage_start":              "🎭 Stage iniciada",
    "stage_end":                "🎭 Stage encerrada",
    "stage_update":             "🎭 Stage atualizada",
    "scheduled_event_create":   "📅 Evento agendado criado",
    "scheduled_event_delete":   "📅 Evento agendado deletado",
    "scheduled_event_update":   "📅 Evento agendado atualizado",
    "webhooks_update":          "🔗 Webhooks atualizados",
    "integration_create":       "🔌 Integração criada",
    "integration_delete":       "🔌 Integração deletada",
    "audit_action":             "📋 Ação de moderação",
}

# Fila pra evitar rate limit no canal de logs
_log_queue: asyncio.Queue = None


class LoggerCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        global _log_queue
        _log_queue = asyncio.Queue()
        self._sender_task = bot.loop.create_task(self._queue_sender())

    def cog_unload(self):
        self._sender_task.cancel()

    # ── Rate-limit safe sender ──────────────────────────────────────
    async def _queue_sender(self):
        await self.bot.wait_until_ready()
        while True:
            embed = await _log_queue.get()
            channel = self.bot.get_channel(LOG_CHANNEL_ID)
            if channel:
                try:
                    await channel.send(embed=embed)
                except discord.HTTPException:
                    pass
            await asyncio.sleep(0.6)  # ~100 msg/min, bem abaixo do limite

    async def send_log(self, embed: discord.Embed):
        await _log_queue.put(embed)

    def _base_embed(self, event_type: str, color: discord.Color) -> discord.Embed:
        label = EVENT_LABELS.get(event_type, event_type)
        return discord.Embed(title=label, color=color, timestamp=datetime.utcnow())

    # ── MENSAGENS ───────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        embed = self._base_embed("message_delete", COLOR["delete"])
        embed.add_field(name="Autor", value=f"{message.author.mention} `{message.author}`")
        embed.add_field(name="Canal", value=message.channel.mention)
        embed.add_field(name="Conteúdo", value=(message.content or "*[sem texto]*")[:1024], inline=False)
        if message.attachments:
            embed.add_field(name="Anexos", value="\n".join(a.filename for a in message.attachments), inline=False)
        embed.set_footer(text=f"UserID: {message.author.id} | MsgID: {message.id}")
        await self.send_log(embed)
        await insert_log(
            guild_id=message.guild.id, event_type="message_delete",
            user_id=message.author.id, user_tag=str(message.author),
            channel_id=message.channel.id, channel_name=message.channel.name,
            content_before=message.content,
        )

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if before.author.bot or before.content == after.content or not before.guild:
            return
        embed = self._base_embed("message_edit", COLOR["edit"])
        embed.add_field(name="Autor", value=f"{before.author.mention} `{before.author}`")
        embed.add_field(name="Canal", value=before.channel.mention)
        embed.add_field(name="Antes",  value=(before.content or "*vazio*")[:1024], inline=False)
        embed.add_field(name="Depois", value=(after.content  or "*vazio*")[:1024], inline=False)
        embed.add_field(name="Link", value=f"[Ir para mensagem]({after.jump_url})", inline=False)
        embed.set_footer(text=f"UserID: {before.author.id}")
        await self.send_log(embed)
        await insert_log(
            guild_id=before.guild.id, event_type="message_edit",
            user_id=before.author.id, user_tag=str(before.author),
            channel_id=before.channel.id, channel_name=before.channel.name,
            content_before=before.content, content_after=after.content,
        )

    @commands.Cog.listener()
    async def on_bulk_message_delete(self, messages: list[discord.Message]):
        if not messages:
            return
        channel = messages[0].channel
        embed = self._base_embed("bulk_delete", COLOR["delete"])
        embed.add_field(name="Canal",      value=channel.mention)
        embed.add_field(name="Quantidade", value=str(len(messages)))
        await self.send_log(embed)
        for msg in messages:
            if msg.author.bot:
                continue
            await insert_log(
                guild_id=msg.guild.id, event_type="bulk_delete",
                user_id=msg.author.id, user_tag=str(msg.author),
                channel_id=channel.id, channel_name=channel.name,
                content_before=msg.content,
            )

    # ── REAÇÕES ─────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_reaction_add(self, reaction: discord.Reaction, user: discord.User):
        if user.bot or not reaction.message.guild:
            return
        embed = self._base_embed("reaction_add", COLOR["reaction"])
        embed.add_field(name="Usuário", value=f"{user.mention} `{user}`")
        embed.add_field(name="Emoji",   value=str(reaction.emoji))
        embed.add_field(name="Canal",   value=reaction.message.channel.mention)
        embed.add_field(name="Mensagem", value=f"[Ver]({reaction.message.jump_url})", inline=False)
        await self.send_log(embed)
        await insert_log(
            guild_id=reaction.message.guild.id, event_type="reaction_add",
            user_id=user.id, user_tag=str(user),
            channel_id=reaction.message.channel.id,
            channel_name=reaction.message.channel.name,
            extra={"emoji": str(reaction.emoji), "message_id": reaction.message.id},
        )

    @commands.Cog.listener()
    async def on_reaction_remove(self, reaction: discord.Reaction, user: discord.User):
        if user.bot or not reaction.message.guild:
            return
        embed = self._base_embed("reaction_remove", COLOR["reaction"])
        embed.add_field(name="Usuário", value=f"{user.mention} `{user}`")
        embed.add_field(name="Emoji",   value=str(reaction.emoji))
        embed.add_field(name="Canal",   value=reaction.message.channel.mention)
        await self.send_log(embed)
        await insert_log(
            guild_id=reaction.message.guild.id, event_type="reaction_remove",
            user_id=user.id, user_tag=str(user),
            channel_id=reaction.message.channel.id,
            channel_name=reaction.message.channel.name,
            extra={"emoji": str(reaction.emoji)},
        )

    @commands.Cog.listener()
    async def on_reaction_clear(self, message: discord.Message, reactions: list):
        if not message.guild:
            return
        embed = self._base_embed("reaction_clear", COLOR["reaction"])
        embed.add_field(name="Canal",    value=message.channel.mention)
        embed.add_field(name="Mensagem", value=f"[Ver]({message.jump_url})")
        embed.add_field(name="Reações removidas", value=str(len(reactions)))
        await self.send_log(embed)
        await insert_log(
            guild_id=message.guild.id, event_type="reaction_clear",
            channel_id=message.channel.id, channel_name=message.channel.name,
            extra={"count": len(reactions)},
        )

    # ── MEMBROS ──────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        age = (datetime.utcnow() - member.created_at.replace(tzinfo=None)).days
        embed = self._base_embed("member_join", COLOR["join"])
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="Usuário", value=f"{member.mention} `{member}`")
        embed.add_field(name="ID",      value=str(member.id))
        embed.add_field(name="Conta criada há", value=f"{age} dias")
        if age < 7:
            embed.add_field(name="⚠️ Alerta", value="Conta nova!", inline=False)
        await self.send_log(embed)
        await insert_log(
            guild_id=member.guild.id, event_type="member_join",
            user_id=member.id, user_tag=str(member),
            extra={"account_age_days": age},
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        roles = [r.name for r in member.roles if r.name != "@everyone"]
        embed = self._base_embed("member_remove", COLOR["leave"])
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="Usuário", value=f"`{member}` ({member.id})")
        if roles:
            embed.add_field(name="Roles", value=", ".join(roles), inline=False)
        await self.send_log(embed)
        await insert_log(
            guild_id=member.guild.id, event_type="member_remove",
            user_id=member.id, user_tag=str(member),
            extra={"roles": roles},
        )

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        changes = {}

        # Timeout
        if before.timed_out_until != after.timed_out_until:
            if after.timed_out_until:
                embed = self._base_embed("member_timeout", COLOR["mod"])
                embed.add_field(name="Usuário",   value=f"{after.mention} `{after}`")
                embed.add_field(name="Expira em", value=after.timed_out_until.strftime("%d/%m/%Y %H:%M"))
                await self.send_log(embed)
                await insert_log(
                    guild_id=after.guild.id, event_type="member_timeout",
                    target_id=after.id, target_tag=str(after),
                    extra={"until": str(after.timed_out_until)},
                )
                return

        if before.nick != after.nick:
            changes["nick"] = {"antes": before.nick, "depois": after.nick}

        added   = [r.name for r in after.roles  if r not in before.roles]
        removed = [r.name for r in before.roles if r not in after.roles]
        if added:   changes["roles_adicionadas"] = added
        if removed: changes["roles_removidas"]   = removed

        if not changes:
            return

        embed = self._base_embed("member_update", COLOR["role"])
        embed.add_field(name="Usuário", value=f"{after.mention} `{after}`")
        for k, v in changes.items():
            embed.add_field(name=k, value=str(v), inline=False)
        await self.send_log(embed)
        await insert_log(
            guild_id=after.guild.id, event_type="member_update",
            user_id=after.id, user_tag=str(after), extra=changes,
        )

    # ── VOZ ──────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        # Movimento de canal
        if before.channel != after.channel:
            if not before.channel:
                etype, desc, color = "voice_join",  f"Entrou em **{after.channel.name}**",                    COLOR["voice"]
            elif not after.channel:
                etype, desc, color = "voice_leave", f"Saiu de **{before.channel.name}**",                     COLOR["leave"]
            else:
                etype, desc, color = "voice_move",  f"**{before.channel.name}** → **{after.channel.name}**",  COLOR["voice"]
            embed = self._base_embed(etype, color)
            embed.add_field(name="Usuário", value=f"{member.mention} `{member}`")
            embed.add_field(name="Canal",   value=desc, inline=False)
            await self.send_log(embed)
            await insert_log(
                guild_id=member.guild.id, event_type=etype,
                user_id=member.id, user_tag=str(member),
                channel_id=after.channel.id if after.channel else before.channel.id,
                channel_name=after.channel.name if after.channel else before.channel.name,
                extra={"before": before.channel.name if before.channel else None,
                       "after":  after.channel.name  if after.channel  else None},
            )
            return

        # Mute/deaf do servidor
        if before.mute != after.mute:
            etype = "voice_mute"
            desc  = "mutado pelo servidor" if after.mute else "desmutado pelo servidor"
            embed = self._base_embed(etype, COLOR["voice"])
            embed.add_field(name="Usuário", value=f"{member.mention} `{member}`")
            embed.add_field(name="Status",  value=desc)
            await self.send_log(embed)
            await insert_log(
                guild_id=member.guild.id, event_type=etype,
                user_id=member.id, user_tag=str(member),
                extra={"muted": after.mute},
            )

        if before.deaf != after.deaf:
            etype = "voice_deafen"
            desc  = "ensurdecido pelo servidor" if after.deaf else "desensurdecido"
            embed = self._base_embed(etype, COLOR["voice"])
            embed.add_field(name="Usuário", value=f"{member.mention} `{member}`")
            embed.add_field(name="Status",  value=desc)
            await self.send_log(embed)
            await insert_log(
                guild_id=member.guild.id, event_type=etype,
                user_id=member.id, user_tag=str(member),
                extra={"deafened": after.deaf},
            )

    # ── MODERAÇÃO ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User):
        embed = self._base_embed("member_ban", COLOR["mod"])
        embed.set_thumbnail(url=user.display_avatar.url)
        embed.add_field(name="Usuário banido", value=f"`{user}` ({user.id})")
        await self.send_log(embed)
        await insert_log(guild_id=guild.id, event_type="member_ban", target_id=user.id, target_tag=str(user))

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User):
        embed = self._base_embed("member_unban", COLOR["mod"])
        embed.add_field(name="Usuário desbanido", value=f"`{user}` ({user.id})")
        await self.send_log(embed)
        await insert_log(guild_id=guild.id, event_type="member_unban", target_id=user.id, target_tag=str(user))

    # ── ROLES ────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role):
        embed = self._base_embed("role_create", COLOR["role"])
        embed.add_field(name="Role", value=f"{role.mention} `{role.name}`")
        embed.add_field(name="ID",   value=str(role.id))
        await self.send_log(embed)
        await insert_log(guild_id=role.guild.id, event_type="role_create", target_id=role.id, target_tag=role.name)

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        embed = self._base_embed("role_delete", COLOR["role"])
        embed.add_field(name="Role", value=f"`{role.name}`")
        embed.add_field(name="ID",   value=str(role.id))
        await self.send_log(embed)
        await insert_log(guild_id=role.guild.id, event_type="role_delete", target_id=role.id, target_tag=role.name)

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role):
        changes = {}
        if before.name  != after.name:  changes["nome"] = {"antes": before.name,  "depois": after.name}
        if before.color != after.color: changes["cor"]  = {"antes": str(before.color), "depois": str(after.color)}
        if before.permissions != after.permissions: changes["permissions"] = "alteradas"
        if not changes: return
        embed = self._base_embed("role_update", COLOR["role"])
        embed.add_field(name="Role", value=f"{after.mention} `{after.name}`")
        for k, v in changes.items():
            embed.add_field(name=k, value=str(v), inline=False)
        await self.send_log(embed)
        await insert_log(guild_id=after.guild.id, event_type="role_update", target_id=after.id, target_tag=after.name, extra=changes)

    # ── CANAIS ───────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        embed = self._base_embed("channel_create", COLOR["channel"])
        embed.add_field(name="Canal", value=f"{channel.mention} `{channel.name}`")
        embed.add_field(name="Tipo",  value=str(channel.type))
        await self.send_log(embed)
        await insert_log(guild_id=channel.guild.id, event_type="channel_create", channel_id=channel.id, channel_name=channel.name)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        embed = self._base_embed("channel_delete", COLOR["channel"])
        embed.add_field(name="Canal", value=f"`{channel.name}`")
        embed.add_field(name="ID",    value=str(channel.id))
        await self.send_log(embed)
        await insert_log(guild_id=channel.guild.id, event_type="channel_delete", channel_id=channel.id, channel_name=channel.name)

    @commands.Cog.listener()
    async def on_guild_channel_update(self, before, after):
        changes = {}
        if before.name != after.name: changes["nome"] = {"antes": before.name, "depois": after.name}
        if hasattr(before, "topic") and before.topic != after.topic:
            changes["topic"] = {"antes": before.topic, "depois": after.topic}
        if not changes: return
        embed = self._base_embed("channel_update", COLOR["channel"])
        embed.add_field(name="Canal", value=after.mention)
        for k, v in changes.items():
            embed.add_field(name=k, value=str(v), inline=False)
        await self.send_log(embed)
        await insert_log(guild_id=after.guild.id, event_type="channel_update", channel_id=after.id, channel_name=after.name, extra=changes)

    # ── THREADS ──────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_thread_create(self, thread: discord.Thread):
        embed = self._base_embed("thread_create", COLOR["thread"])
        embed.add_field(name="Thread",  value=f"{thread.mention} `{thread.name}`")
        embed.add_field(name="Canal pai", value=f"<#{thread.parent_id}>")
        embed.add_field(name="Criado por", value=str(thread.owner) if thread.owner else "?")
        await self.send_log(embed)
        await insert_log(
            guild_id=thread.guild.id, event_type="thread_create",
            user_id=thread.owner_id, channel_id=thread.id, channel_name=thread.name,
            extra={"parent_id": thread.parent_id},
        )

    @commands.Cog.listener()
    async def on_thread_delete(self, thread: discord.Thread):
        embed = self._base_embed("thread_delete", COLOR["thread"])
        embed.add_field(name="Thread",    value=f"`{thread.name}`")
        embed.add_field(name="Canal pai", value=f"<#{thread.parent_id}>")
        await self.send_log(embed)
        await insert_log(guild_id=thread.guild.id, event_type="thread_delete", channel_id=thread.id, channel_name=thread.name)

    @commands.Cog.listener()
    async def on_thread_update(self, before: discord.Thread, after: discord.Thread):
        changes = {}
        if before.name     != after.name:     changes["nome"]    = {"antes": before.name,     "depois": after.name}
        if before.archived != after.archived: changes["arquivada"] = after.archived
        if before.locked   != after.locked:   changes["travada"]   = after.locked
        if not changes: return
        embed = self._base_embed("thread_update", COLOR["thread"])
        embed.add_field(name="Thread", value=f"`{after.name}`")
        for k, v in changes.items():
            embed.add_field(name=k, value=str(v), inline=False)
        await self.send_log(embed)
        await insert_log(guild_id=after.guild.id, event_type="thread_update", channel_id=after.id, channel_name=after.name, extra=changes)

    @commands.Cog.listener()
    async def on_thread_member_join(self, member: discord.ThreadMember):
        thread = member.thread
        embed = self._base_embed("thread_member_join", COLOR["thread"])
        embed.add_field(name="Thread",  value=f"`{thread.name}`")
        embed.add_field(name="Usuário", value=f"<@{member.id}>")
        await self.send_log(embed)
        await insert_log(guild_id=thread.guild.id, event_type="thread_member_join", user_id=member.id, channel_id=thread.id, channel_name=thread.name)

    @commands.Cog.listener()
    async def on_thread_member_remove(self, member: discord.ThreadMember):
        thread = member.thread
        embed = self._base_embed("thread_member_remove", COLOR["thread"])
        embed.add_field(name="Thread",  value=f"`{thread.name}`")
        embed.add_field(name="Usuário", value=f"<@{member.id}>")
        await self.send_log(embed)
        await insert_log(guild_id=thread.guild.id, event_type="thread_member_remove", user_id=member.id, channel_id=thread.id, channel_name=thread.name)

    # ── EMOJIS & STICKERS ────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_emojis_update(self, guild: discord.Guild, before: list, after: list):
        added   = [e for e in after  if e not in before]
        removed = [e for e in before if e not in after]
        for e in added:
            embed = self._base_embed("emoji_create", COLOR["emoji"])
            embed.add_field(name="Emoji", value=f"`:{e.name}:` {e}")
            await self.send_log(embed)
            await insert_log(guild_id=guild.id, event_type="emoji_create", target_id=e.id, target_tag=e.name)
        for e in removed:
            embed = self._base_embed("emoji_delete", COLOR["emoji"])
            embed.add_field(name="Emoji", value=f"`:{e.name}:`")
            await self.send_log(embed)
            await insert_log(guild_id=guild.id, event_type="emoji_delete", target_id=e.id, target_tag=e.name)

    @commands.Cog.listener()
    async def on_guild_stickers_update(self, guild: discord.Guild, before: list, after: list):
        added   = [s for s in after  if s not in before]
        removed = [s for s in before if s not in after]
        for s in added:
            embed = self._base_embed("sticker_create", COLOR["emoji"])
            embed.add_field(name="Sticker", value=f"`{s.name}`")
            await self.send_log(embed)
            await insert_log(guild_id=guild.id, event_type="sticker_create", target_id=s.id, target_tag=s.name)
        for s in removed:
            embed = self._base_embed("sticker_delete", COLOR["emoji"])
            embed.add_field(name="Sticker", value=f"`{s.name}`")
            await self.send_log(embed)
            await insert_log(guild_id=guild.id, event_type="sticker_delete", target_id=s.id, target_tag=s.name)

    # ── SERVIDOR ─────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_update(self, before: discord.Guild, after: discord.Guild):
        changes = {}
        if before.name != after.name:   changes["nome"]  = {"antes": before.name,  "depois": after.name}
        if before.icon != after.icon:   changes["ícone"] = "alterado"
        if before.banner != after.banner: changes["banner"] = "alterado"
        if not changes: return
        embed = self._base_embed("guild_update", COLOR["server"])
        for k, v in changes.items():
            embed.add_field(name=k, value=str(v), inline=False)
        await self.send_log(embed)
        await insert_log(guild_id=after.id, event_type="guild_update", extra=changes)

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite):
        embed = self._base_embed("invite_create", COLOR["server"])
        embed.add_field(name="Criado por", value=f"`{invite.inviter}` ({invite.inviter.id})" if invite.inviter else "?")
        embed.add_field(name="Código",     value=invite.code)
        embed.add_field(name="Canal",      value=invite.channel.mention if invite.channel else "?")
        embed.add_field(name="Usos máx.",  value=str(invite.max_uses or "∞"))
        embed.add_field(name="Expira em",  value=(str(invite.max_age) + "s") if invite.max_age else "Nunca")
        await self.send_log(embed)
        await insert_log(
            guild_id=invite.guild.id, event_type="invite_create",
            user_id=invite.inviter.id if invite.inviter else None,
            user_tag=str(invite.inviter) if invite.inviter else None,
            extra={"code": invite.code, "max_uses": invite.max_uses},
        )

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite):
        embed = self._base_embed("invite_delete", COLOR["server"])
        embed.add_field(name="Código", value=invite.code)
        embed.add_field(name="Canal",  value=invite.channel.mention if invite.channel else "?")
        await self.send_log(embed)
        await insert_log(guild_id=invite.guild.id, event_type="invite_delete", extra={"code": invite.code})

    # ── STAGE ────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_stage_instance_create(self, stage: discord.StageInstance):
        embed = self._base_embed("stage_start", COLOR["stage"])
        embed.add_field(name="Tópico", value=stage.topic)
        embed.add_field(name="Canal",  value=f"<#{stage.channel_id}>")
        await self.send_log(embed)
        await insert_log(guild_id=stage.guild_id, event_type="stage_start", channel_id=stage.channel_id, extra={"topic": stage.topic})

    @commands.Cog.listener()
    async def on_stage_instance_delete(self, stage: discord.StageInstance):
        embed = self._base_embed("stage_end", COLOR["stage"])
        embed.add_field(name="Tópico", value=stage.topic)
        await self.send_log(embed)
        await insert_log(guild_id=stage.guild_id, event_type="stage_end", extra={"topic": stage.topic})

    # ── EVENTOS AGENDADOS ────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_scheduled_event_create(self, event: discord.ScheduledEvent):
        embed = self._base_embed("scheduled_event_create", COLOR["schedule"])
        embed.add_field(name="Evento",    value=event.name)
        embed.add_field(name="Criado por", value=str(event.creator) if event.creator else "?")
        embed.add_field(name="Início",    value=event.start_time.strftime("%d/%m/%Y %H:%M"))
        await self.send_log(embed)
        await insert_log(guild_id=event.guild_id, event_type="scheduled_event_create", extra={"name": event.name})

    @commands.Cog.listener()
    async def on_scheduled_event_delete(self, event: discord.ScheduledEvent):
        embed = self._base_embed("scheduled_event_delete", COLOR["schedule"])
        embed.add_field(name="Evento", value=event.name)
        await self.send_log(embed)
        await insert_log(guild_id=event.guild_id, event_type="scheduled_event_delete", extra={"name": event.name})

    # ── WEBHOOKS / INTEGRAÇÕES ───────────────────────────────────────

    @commands.Cog.listener()
    async def on_webhooks_update(self, channel):
        embed = self._base_embed("webhooks_update", COLOR["webhook"])
        embed.add_field(name="Canal", value=channel.mention)
        await self.send_log(embed)
        await insert_log(guild_id=channel.guild.id, event_type="webhooks_update", channel_id=channel.id, channel_name=channel.name)

    @commands.Cog.listener()
    async def on_integration_create(self, integration: discord.Integration):
        embed = self._base_embed("integration_create", COLOR["integration"])
        embed.add_field(name="Integração", value=integration.name)
        embed.add_field(name="Tipo",       value=integration.type)
        await self.send_log(embed)
        await insert_log(guild_id=integration.guild.id, event_type="integration_create", extra={"name": integration.name, "type": integration.type})

    @commands.Cog.listener()
    async def on_integration_delete(self, integration: discord.Integration):
        embed = self._base_embed("integration_delete", COLOR["integration"])
        embed.add_field(name="Integração", value=integration.name)
        await self.send_log(embed)
        await insert_log(guild_id=integration.guild.id, event_type="integration_delete", extra={"name": integration.name})

    # ── AUDIT LOG ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry: discord.AuditLogEntry):
        skip = {
            discord.AuditLogAction.ban,
            discord.AuditLogAction.unban,
            discord.AuditLogAction.member_update,
            discord.AuditLogAction.message_delete,
        }
        if entry.action in skip:
            return
        embed = self._base_embed("audit_action", COLOR["audit"])
        embed.add_field(name="Ação",         value=entry.action.name)
        embed.add_field(name="Executado por", value=f"`{entry.user}`" if entry.user else "?")
        if entry.target:
            embed.add_field(name="Alvo", value=f"`{entry.target}`")
        if entry.reason:
            embed.add_field(name="Motivo", value=entry.reason, inline=False)
        await self.send_log(embed)
        await insert_log(
            guild_id=entry.guild.id,
            event_type=f"audit_{entry.action.name}",
            user_id=entry.user.id if entry.user else None,
            user_tag=str(entry.user) if entry.user else None,
            target_id=getattr(entry.target, "id", None),
            target_tag=str(entry.target) if entry.target else None,
            extra={"reason": entry.reason},
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(LoggerCog(bot))
