import re

import discord
from discord import app_commands
from discord.ext import commands


class PlainMessageModal(discord.ui.Modal, title="Nachricht senden"):
    message_text = discord.ui.TextInput(label="Nachricht", style=discord.TextStyle.paragraph,
                                        max_length=4000, placeholder="Schreibe hier deine Nachricht ...")

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.channel.send(self.message_text.value,
            allowed_mentions=discord.AllowedMentions(everyone=True, users=True, roles=True))
        await interaction.response.send_message("Deine Nachricht wurde gesendet.", ephemeral=True)


class EmbedColorModal(discord.ui.Modal, title="Embed-Farbe"):
    color_code = discord.ui.TextInput(label="Hex-Farbcode", placeholder="#5865F2 (optional)",
                                      required=False, max_length=7)

    def __init__(self, channel, title_text, body_text, message_text, thumbnail_url, image_url):
        super().__init__()
        self.channel = channel
        self.title_text = title_text
        self.body_text = body_text
        self.message_text = message_text
        self.thumbnail_url = thumbnail_url
        self.image_url = image_url

    async def on_submit(self, interaction: discord.Interaction):
        raw_color = self.color_code.value.strip()
        if raw_color and not re.fullmatch(r"#?[0-9a-fA-F]{6}", raw_color):
            return await interaction.response.send_message(
                "Ungültiger Farbcode. Bitte nutze zum Beispiel #5865F2.", ephemeral=True)

        color_value = int(raw_color.lstrip("#"), 16) if raw_color else 0x5865F2
        embed = discord.Embed(title=self.title_text or None,
                              description=self.body_text or None,
                              color=discord.Color(color_value))
        try:
            if self.thumbnail_url:
                embed.set_thumbnail(url=self.thumbnail_url)
            if self.image_url:
                embed.set_image(url=self.image_url)
            await self.channel.send(
                content=self.message_text or None, embed=embed,
                allowed_mentions=discord.AllowedMentions(everyone=True, users=True, roles=True))
        except (discord.HTTPException, discord.InvalidArgument, ValueError):
            return await interaction.response.send_message(
                "Die Nachricht konnte nicht gesendet werden. Prüfe bitte die Bild-URLs "
                "und ob der Bot in diesem Kanal Nachrichten und Embeds senden darf.",
                ephemeral=True)

        await interaction.response.send_message("Dein Embed wurde gesendet.", ephemeral=True)


class EmbedMessageModal(discord.ui.Modal, title="Embed erstellen"):
    title_text = discord.ui.TextInput(label="Titel", required=False, max_length=256,
                                      placeholder="Titel des Embeds")
    body_text = discord.ui.TextInput(label="Embed-Text", style=discord.TextStyle.paragraph,
                                     required=False, max_length=4000,
                                     placeholder="Der Text innerhalb des Embeds")
    message_text = discord.ui.TextInput(label="Normaler Nachrichtentext (optional)",
                                        style=discord.TextStyle.paragraph, required=False,
                                        max_length=2000,
                                        placeholder="Zum Beispiel ein Ping oder zusätzlicher Text")
    thumbnail_url = discord.ui.TextInput(label="Thumbnail-URL (optional)", required=False,
                                          max_length=400, placeholder="https://...")
    image_url = discord.ui.TextInput(label="Embed-Bild-URL (optional)", required=False,
                                     max_length=400, placeholder="https://...")

    def __init__(self, channel):
        super().__init__()
        self.channel = channel

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.send_modal(EmbedColorModal(
            self.channel, self.title_text.value.strip(), self.body_text.value.strip(),
            self.message_text.value.strip(), self.thumbnail_url.value.strip(),
            self.image_url.value.strip()))


class MessageTypeSelect(discord.ui.Select):
    def __init__(self, channel):
        self.channel = channel
        options = [
            discord.SelectOption(label="Normale Message", value="plain",
                                 description="Eine normale Nachricht senden"),
            discord.SelectOption(label="Embed", value="embed",
                                 description="Ein Embed mit Titel, Text und Bild erstellen")]
        super().__init__(placeholder="Nachrichtentyp auswählen ...", min_values=1,
                         max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "plain":
            await interaction.response.send_modal(PlainMessageModal())
        else:
            await interaction.response.send_modal(EmbedMessageModal(self.channel))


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

    @app_commands.command(name="message",
                          description="Sendet eine normale Nachricht oder ein gestaltetes Embed.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def message(self, interaction: discord.Interaction):
        if interaction.channel is None:
            return await interaction.response.send_message(
                "Dieser Befehl funktioniert nur in einem Textkanal.", ephemeral=True)
        view = MessageTypeView(interaction.channel, interaction.user.id)
        await interaction.response.send_message("Was möchtest du senden?",
                                                 view=view, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(MessageCommand(bot))
