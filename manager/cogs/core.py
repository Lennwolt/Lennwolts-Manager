import discord
from discord import app_commands
from discord.ext import commands

from .. import database


class VerifyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Jetzt verifizieren", style=discord.ButtonStyle.success, custom_id="lm:verify")
    async def verify(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = await database.setting(interaction.guild_id)
        role_id = cfg.get("verified_role_id")
        role = interaction.guild.get_role(role_id) if role_id else None
        me = interaction.guild.me
        if not role or not me:
            return await interaction.response.send_message("Das Verifizierungssystem ist noch nicht eingerichtet.", ephemeral=True)
        if role >= me.top_role:
            return await interaction.response.send_message("Die Verifizierungsrolle liegt über meiner höchsten Rolle.", ephemeral=True)
        try:
            await interaction.user.add_roles(role, reason="Selbstverifizierung")
            old_id = cfg.get("unverified_role_id")
            old_role = interaction.guild.get_role(old_id) if old_id else None
            if old_role and old_role < me.top_role:
                await interaction.user.remove_roles(old_role, reason="Verifizierung abgeschlossen")
        except discord.Forbidden:
            return await interaction.response.send_message("Mir fehlen die nötigen Rollenrechte.", ephemeral=True)
        await interaction.response.send_message("Du bist jetzt verifiziert. Willkommen!", ephemeral=True)


class Core(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="manager_setup", description="Initialisiert die Bot-Einstellungen für diesen Server.")
    @app_commands.checks.has_permissions(administrator=True)
    async def manager_setup(self, interaction: discord.Interaction):
        await database.ensure_guild(interaction.guild_id)
        embed = discord.Embed(title="Lennwolts Manager", description="Die Grundkonfiguration wurde angelegt. Richte nun Log- und Willkommenskanäle ein.", color=discord.Color.blurple())
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="set_log_channel", description="Legt den allgemeinen Log-Kanal fest.")
    @app_commands.checks.has_permissions(administrator=True)
    async def set_log_channel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await database.execute("UPDATE guild_settings SET log_channel_id=? WHERE guild_id=?", (channel.id, interaction.guild_id))
        await interaction.response.send_message(f"Log-Kanal gesetzt: {channel.mention}", ephemeral=True)

    @app_commands.command(name="set_welcome_channel", description="Legt den Kanal für Willkommen und Verabschiedungen fest.")
    @app_commands.checks.has_permissions(administrator=True)
    async def set_welcome_channel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await database.execute("UPDATE guild_settings SET welcome_channel_id=? WHERE guild_id=?", (channel.id, interaction.guild_id))
        await interaction.response.send_message(f"Willkommens-Kanal gesetzt: {channel.mention}", ephemeral=True)

    @app_commands.command(name="set_autorole", description="Legt die Rolle fest, die neue Mitglieder erhalten.")
    @app_commands.checks.has_permissions(administrator=True)
    async def set_autorole(self, interaction: discord.Interaction, role: discord.Role):
        me = interaction.guild.me
        if not me or role >= me.top_role:
            return await interaction.response.send_message("Diese Rolle liegt über oder auf meiner höchsten Rolle.", ephemeral=True)
        await database.execute("UPDATE guild_settings SET autorole_id=? WHERE guild_id=?", (role.id, interaction.guild_id))
        await interaction.response.send_message(f"Auto-Rolle gesetzt: {role.mention}", ephemeral=True)

    @app_commands.command(name="verify_panel", description="Sendet ein Verifizierungs-Panel.")
    @app_commands.checks.has_permissions(administrator=True)
    async def verify_panel(self, interaction: discord.Interaction, verified_role: discord.Role, unverified_role: discord.Role | None = None):
        await database.execute("UPDATE guild_settings SET verified_role_id=?, unverified_role_id=? WHERE guild_id=?", (verified_role.id, unverified_role.id if unverified_role else None, interaction.guild_id))
        embed = discord.Embed(title="Server-Verifizierung", description="Klicke auf den Button, um dich zu verifizieren.", color=discord.Color.green())
        await interaction.channel.send(embed=embed, view=VerifyView())
        await interaction.response.send_message("Verifizierungs-Panel wurde erstellt.", ephemeral=True)

    @app_commands.command(name="set_ticket_config", description="Legt Kategorie und Support-Rolle für Tickets fest.")
    @app_commands.checks.has_permissions(administrator=True)
    async def set_ticket_config(self, interaction: discord.Interaction, category: discord.CategoryChannel, support_role: discord.Role):
        await database.execute("UPDATE guild_settings SET ticket_category_id=?, ticket_support_role_id=? WHERE guild_id=?", (category.id, support_role.id, interaction.guild_id))
        await interaction.response.send_message("Ticket-Konfiguration gespeichert.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Core(bot))
    bot.add_view(VerifyView())
