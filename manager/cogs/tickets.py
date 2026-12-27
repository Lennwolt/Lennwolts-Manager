import asyncio

import discord
from discord import app_commands
from discord.ext import commands

from .. import database


class TicketOpenView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Ticket erstellen", style=discord.ButtonStyle.primary, emoji="🎫", custom_id="lm:ticket_open")
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = await database.setting(interaction.guild_id)
        category = interaction.guild.get_channel(cfg.get("ticket_category_id")) if cfg.get("ticket_category_id") else None
        support_role = interaction.guild.get_role(cfg.get("ticket_support_role_id")) if cfg.get("ticket_support_role_id") else None
        if not isinstance(category, discord.CategoryChannel) or support_role is None:
            return await interaction.response.send_message("Das Ticketsystem ist noch nicht vollständig konfiguriert.", ephemeral=True)
        existing = await database.fetchone("SELECT channel_id FROM tickets WHERE guild_id=? AND opener_id=? AND status='open'", (interaction.guild_id, interaction.user.id))
        if existing and interaction.guild.get_channel(existing["channel_id"]):
            return await interaction.response.send_message(f"Du hast bereits ein offenes Ticket: <#{existing['channel_id']}>", ephemeral=True)
        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            support_role: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        }
        channel = await interaction.guild.create_text_channel(name=f"ticket-{interaction.user.name}".lower()[:90], category=category, overwrites=overwrites, reason=f"Ticket von {interaction.user}")
        await database.execute("INSERT INTO tickets (guild_id, channel_id, opener_id) VALUES (?, ?, ?)", (interaction.guild_id, channel.id, interaction.user.id))
        embed = discord.Embed(title="Support-Ticket", description=f"Hallo {interaction.user.mention}! Beschreibe dein Anliegen. Das Team meldet sich hier.", color=discord.Color.blurple())
        await channel.send(content=support_role.mention, embed=embed, view=TicketControlView())
        await interaction.response.send_message(f"Dein Ticket wurde erstellt: {channel.mention}", ephemeral=True)


class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Ticket schließen", style=discord.ButtonStyle.danger, emoji="🔒", custom_id="lm:ticket_close")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        row = await database.fetchone("SELECT * FROM tickets WHERE channel_id=? AND status='open'", (interaction.channel_id,))
        if not row:
            return await interaction.response.send_message("Dieses Ticket ist nicht als offen registriert.", ephemeral=True)
        cfg = await database.setting(interaction.guild_id)
        support_role = interaction.guild.get_role(cfg.get("ticket_support_role_id")) if cfg.get("ticket_support_role_id") else None
        is_opener = interaction.user.id == row["opener_id"]
        is_support = support_role and support_role in interaction.user.roles
        if not (is_opener or is_support or interaction.user.guild_permissions.manage_channels):
            return await interaction.response.send_message("Du darfst dieses Ticket nicht schließen.", ephemeral=True)
        await database.execute("UPDATE tickets SET status='closed', closed_at=CURRENT_TIMESTAMP WHERE channel_id=?", (interaction.channel_id,))
        await interaction.response.send_message("Ticket wird geschlossen. Der Kanal wird in 5 Sekunden gelöscht.")
        await interaction.channel.send(f"Geschlossen von {interaction.user.mention}.")
        await asyncio.sleep(5)
        await interaction.channel.delete(reason="Ticket geschlossen")


class Tickets(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="ticket_panel", description="Postet das Ticket-Erstellungs-Panel.")
    @app_commands.checks.has_permissions(administrator=True)
    async def ticket_panel(self, interaction: discord.Interaction):
        embed = discord.Embed(title="Support-Center", description="Klicke auf den Button, um ein privates Support-Ticket zu eröffnen.", color=discord.Color.blurple())
        await interaction.channel.send(embed=embed, view=TicketOpenView())
        await interaction.response.send_message("Ticket-Panel wurde gepostet.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Tickets(bot))
    bot.add_view(TicketOpenView())
    bot.add_view(TicketControlView())
