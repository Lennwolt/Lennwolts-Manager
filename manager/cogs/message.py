import re

import discord
from discord import app_commands
from discord.ext import commands


class PlainMessageModal(discord.ui.Modal, title="Nachricht senden"):
    message_text = discord.ui.TextInput(
        label="Nachricht", style=discord.TextStyle.paragraph,
        max_length=2000, placeholder="Schreibe hier deine Nachricht ...")

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.channel is None:
            return await interaction.response.send_message(
                "Dieser Befehl funktioniert nur in einem Textkanal.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.channel.send(
                self.message_text.value,
                allowed_mentions=discord.AllowedMentions(everyone=True, users=True, roles=True))
        except discord.HTTPException:
            return await interaction.followup.send(
                "Die Nachricht konnte nicht gesendet werden. Prüfe, ob der Bot in diesem Kanal schreiben darf.",
                ephemeral=True)
        await interaction.followup.send(
            "Deine Nachricht wurde gesendet.", ephemeral=True)


class EmbedMessageModal(discord.ui.Modal, title="Embed erstellen"):
    title_text = discord.ui.TextInput(
        label="Titel", required=False, max_length=256, placeholder="Titel des Embeds")
    body_text = discord.ui.TextInput(
        label="Embed-Text", style=discord.TextStyle.paragraph,
        required=False, max_length=4000, placeholder="Der Text innerhalb des Embeds")
    message_text = discord.ui.TextInput(
        label="Normaler Nachrichtentext (optional)",
        style=discord.TextStyle.paragraph, required=False, max_length=2000,
        placeholder="Zum Beispiel ein Ping oder zusätzlicher Text")
    color_code = discord.ui.TextInput(
        label="Embed-Farbe als Hex-Code (optional)",
        required=False, max_length=7, placeholder="#5865F2")

    def __init__(self, channel, thumbnail_file=None, image_file=None):
        super().__init__()
        self.channel = channel
        self.thumbnail_file = thumbnail_file
        self.image_file = image_file

    async def on_submit(self, interaction: discord.Interaction):
        raw_color = self.color_code.value.strip()
        if raw_color and not re.fullmatch(r"#?[0-9a-fA-F]{6}", raw_color):
            return await interaction.response.send_message(
                "Ungültiger Farbcode. Bitte nutze zum Beispiel #5865F2.",
                ephemeral=True)

        color_value = int(raw_color.lstrip("#"), 16) if raw_color else 0x5865F2
        embed = discord.Embed(
            title=self.title_text.value.strip() or None,
            description=self.body_text.value.strip() or None,
            color=discord.Color(color_value))
        await interaction.response.defer(ephemeral=True)
        try:
            if self.thumbnail_file:
                embed.set_thumbnail(url=self.thumbnail_file.url)
            if self.image_file:
                embed.set_image(url=self.image_file.url)
            await self.channel.send(
                content=self.message_text.value.strip() or None,
                embed=embed,
                allowed_mentions=discord.AllowedMentions(
                    everyone=True, users=True, roles=True))
        except (discord.HTTPException, discord.InvalidArgument, ValueError):
            return await interaction.followup.send(
                "Die Nachricht konnte nicht gesendet werden. Prüfe bitte die Bild-URLs "
                "und ob der Bot in diesem Kanal Nachrichten und Embeds senden darf.",
                ephemeral=True)

        await interaction.followup.send(
            "Dein Embed wurde gesendet.", ephemeral=True)


class MessageTypeSelect(discord.ui.Select):
    def __init__(self, channel, owner_id: int, thumbnail_file=None, image_file=None):
        self.channel = channel
        self.thumbnail_file = thumbnail_file
        self.image_file = image_file
        options = [
            discord.SelectOption(
                label="Normale Message", value="plain",
                description="Eine normale Nachricht senden"),
            discord.SelectOption(
                label="Embed", value="embed",
                description="Ein Embed mit Titel, Text, Bildern und Farbe erstellen")]
        super().__init__(
            placeholder="Nachrichtentyp auswählen ...",
            min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "plain":
            await interaction.response.send_modal(PlainMessageModal())
        else:
            await interaction.response.send_modal(EmbedMessageModal(
                self.channel, self.thumbnail_file, self.image_file))


class MessageTypeView(discord.ui.View):
    def __init__(self, channel, owner_id: int):
        super().__init__(timeout=180)
        self.owner_id = owner_id
        self.add_item(MessageTypeSelect(channel))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Dieses Menü gehört einer anderen Person.", ephemeral=True)
            return False
        return True


class MessageCommand(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="message",
        description="Sendet eine normale Nachricht oder ein gestaltetes Embed.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def message(
        self, interaction: discord.Interaction,
        thumbnail: discord.Attachment = None,
        bild: discord.Attachment = None,
    ):
        if interaction.channel is None:
            return await interaction.response.send_message(
                "Dieser Befehl funktioniert nur in einem Textkanal.",
                ephemeral=True)
        view = MessageTypeView(
            interaction.channel, interaction.user.id, thumbnail, bild)
        await interaction.response.send_message(
            "Was möchtest du senden?", view=view, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(MessageCommand(bot))
