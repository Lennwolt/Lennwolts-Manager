import logging

import discord
from discord.ext import commands

from . import database


class LennwoltsManager(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.members = True
        intents.guilds = True
        intents.message_content = True
        intents.moderation = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self) -> None:
        await database.initialize()

        # Alte globale Slash-Commands zuerst bei Discord entfernen.
        self.tree.clear_commands(guild=None)
        await self.tree.sync()

        # Danach die aktuellen Commands laden und neu veröffentlichen.
        await self.load_extension("manager.cogs.core")
        await self.load_extension("manager.cogs.moderation")
        await self.load_extension("manager.cogs.tickets")
        await self.tree.sync()

    async def sync_guild_commands(self, guild: discord.Guild) -> None:
        """Löscht alte Server-Commands und veröffentlicht anschließend die aktuellen."""
        # Zuerst die bei Discord gespeicherten Guild-Commands wirklich entfernen.
        self.tree.clear_commands(guild=guild)
        await self.tree.sync(guild=guild)

        # Erst danach die aktuellen globalen Commands für diesen Server kopieren.
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)
        print(f"Slash-Commands für {guild.name} aktualisiert.")

    async def on_ready(self) -> None:
        print(f"Angemeldet als {self.user} (ID: {self.user.id})")
        for guild in self.guilds:
            try:
                await self.sync_guild_commands(guild)
            except discord.HTTPException as error:
                logging.warning("Slash-Command-Sync für %s fehlgeschlagen: %s", guild.id, error)
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="den Server",
            )
        )

    async def on_guild_join(self, guild: discord.Guild) -> None:
        try:
            await self.sync_guild_commands(guild)
        except discord.HTTPException as error:
            logging.warning("Slash-Command-Sync für neuen Server %s fehlgeschlagen: %s", guild.id, error)

    async def on_member_join(self, member: discord.Member) -> None:
        cfg = await database.setting(member.guild.id)
        role_id = cfg.get("autorole_id")
        role = member.guild.get_role(role_id) if role_id else None
        me = member.guild.me
        if role and me and role < me.top_role:
            try:
                await member.add_roles(role, reason="Automatische Begrüßungsrolle")
                await database.execute(
                    "INSERT INTO audit_events "
                    "(guild_id, target_id, event_type, details) VALUES (?, ?, ?, ?)",
                    (member.guild.id, member.id, "autorole", f"Rolle {role.id} vergeben"),
                )
            except discord.HTTPException:
                pass

        channel_id = cfg.get("welcome_channel_id")
        channel = member.guild.get_channel(channel_id) if channel_id else None
        if channel:
            text = cfg.get("welcome_message") or "Willkommen {mention} auf **{server}**!"
            embed = discord.Embed(
                description=text.format(
                    mention=member.mention,
                    user=str(member),
                    server=member.guild.name,
                ),
                color=discord.Color.blurple(),
            )
            embed.set_thumbnail(url=member.display_avatar.url)
            embed.set_footer(text=f"Mitglied #{member.guild.member_count}")
            await channel.send(embed=embed)

    async def on_member_remove(self, member: discord.Member) -> None:
        cfg = await database.setting(member.guild.id)
        channel_id = cfg.get("welcome_channel_id")
        channel = member.guild.get_channel(channel_id) if channel_id else None
        if channel:
            text = cfg.get("leave_message") or "{user} hat den Server verlassen."
            await channel.send(
                text.format(user=discord.utils.escape_markdown(str(member)))
            )
        await database.execute(
            "INSERT INTO audit_events "
            "(guild_id, target_id, event_type, details) VALUES (?, ?, ?, ?)",
            (member.guild.id, member.id, "member_leave", f"{member} ({member.id})"),
        )
