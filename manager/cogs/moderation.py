from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

from .. import database


class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def record(self, guild_id: int, actor_id: int, target_id: int, kind: str, details: str):
        await database.execute("INSERT INTO audit_events (guild_id, actor_id, target_id, event_type, details) VALUES (?, ?, ?, ?, ?)", (guild_id, actor_id, target_id, kind, details))
        cfg = await database.setting(guild_id)
        channel = self.bot.get_channel(cfg.get("log_channel_id")) if cfg.get("log_channel_id") else None
        if channel:
            embed = discord.Embed(title=f"Moderation: {kind}", description=details, color=discord.Color.orange())
            embed.add_field(name="Moderator", value=f"<@{actor_id}>")
            embed.add_field(name="Betroffen", value=f"<@{target_id}>")
            await channel.send(embed=embed)

    def can_moderate(self, interaction: discord.Interaction, member: discord.Member) -> bool:
        me = interaction.guild.me
        return (member.id != interaction.user.id and member.id != interaction.guild.owner_id and member.top_role < interaction.user.top_role and me is not None and member.top_role < me.top_role)

    @app_commands.command(name="warn", description="Verwarnt ein Mitglied und speichert den Vorgang.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warn(self, interaction: discord.Interaction, member: discord.Member, reason: str):
        if not self.can_moderate(interaction, member):
            return await interaction.response.send_message("Du kannst dieses Mitglied aufgrund der Rollen-Hierarchie nicht verwarnen.", ephemeral=True)
        await database.execute("INSERT INTO warnings (guild_id, user_id, moderator_id, reason) VALUES (?, ?, ?, ?)", (interaction.guild_id, member.id, interaction.user.id, reason[:1000]))
        await self.record(interaction.guild_id, interaction.user.id, member.id, "warn", reason[:1000])
        await interaction.response.send_message(f"{member.mention} wurde verwarnt. Der Vorgang wurde gespeichert.", ephemeral=True)

    @app_commands.command(name="warnings", description="Zeigt gespeicherte Verwarnungen eines Mitglieds.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warnings(self, interaction: discord.Interaction, member: discord.Member):
        rows = await database.fetchall("SELECT id, moderator_id, reason, created_at FROM warnings WHERE guild_id=? AND user_id=? ORDER BY id DESC LIMIT 10", (interaction.guild_id, member.id))
        if not rows:
            return await interaction.response.send_message("Keine Verwarnungen gefunden.", ephemeral=True)
        embed = discord.Embed(title=f"Verwarnungen für {member}", color=discord.Color.orange())
        for row in rows:
            embed.add_field(name=f"#{row['id']} · {row['created_at']}", value=f"Von <@{row['moderator_id']}>\n{row['reason']}", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="timeout", description="Gibt einem Mitglied einen Timeout.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def timeout(self, interaction: discord.Interaction, member: discord.Member, minutes: app_commands.Range[int, 1, 40320], reason: str):
        if not self.can_moderate(interaction, member):
            return await interaction.response.send_message("Aktion wegen Rollen-Hierarchie nicht möglich.", ephemeral=True)
        await member.timeout(discord.utils.utcnow() + timedelta(minutes=minutes), reason=reason[:500])
        await self.record(interaction.guild_id, interaction.user.id, member.id, "timeout", f"{minutes} Minuten · {reason}")
        await interaction.response.send_message(f"Timeout für {member.mention} gesetzt.", ephemeral=True)

    @app_commands.command(name="ban", description="Bannt ein Mitglied.")
    @app_commands.checks.has_permissions(ban_members=True)
    async def ban(self, interaction: discord.Interaction, member: discord.Member, reason: str):
        if not self.can_moderate(interaction, member):
            return await interaction.response.send_message("Aktion wegen Rollen-Hierarchie nicht möglich.", ephemeral=True)
        await member.ban(reason=reason[:500], delete_message_seconds=0)
        await self.record(interaction.guild_id, interaction.user.id, member.id, "ban", reason[:1000])
        await interaction.response.send_message(f"{member} wurde gebannt.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Moderation(bot))
