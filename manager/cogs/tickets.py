import asyncio
import json

import discord
from discord import app_commands
from discord.ext import commands

from .. import database

DEFAULT_PANEL_MESSAGE = "Wähle unten eine Kategorie aus, um ein Ticket zu öffnen."
DEFAULT_WELCOME = "Willkommen {mention}! Bitte beschreibe dein Anliegen. Unser Team meldet sich so bald wie möglich."


class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Ticket schließen", style=discord.ButtonStyle.danger,
                       emoji="🔒", custom_id="lm:ticket_close")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        row = await database.fetchone(
            "SELECT * FROM tickets WHERE channel_id=? AND status='open'",
            (interaction.channel_id,),
        )
        if not row:
            return await interaction.response.send_message(
                "Dieses Ticket ist nicht als offen registriert.", ephemeral=True
            )
        panel = await database.fetchone(
            "SELECT categories_json, support_role_id FROM ticket_panels WHERE guild_id=?",
            (interaction.guild_id,),
        )
        support_ids = {panel["support_role_id"]} if panel and panel["support_role_id"] else set()
        if panel:
            for item in json.loads(panel["categories_json"]):
                if item.get("support_role_id"):
                    support_ids.add(item["support_role_id"])
        is_support = any(role.id in support_ids for role in interaction.user.roles)
        if not (interaction.user.id == row["opener_id"] or is_support
                or interaction.user.guild_permissions.manage_channels):
            return await interaction.response.send_message(
                "Du darfst dieses Ticket nicht schließen.", ephemeral=True
            )
        await database.execute(
            "UPDATE tickets SET status='closed', closed_at=CURRENT_TIMESTAMP WHERE channel_id=?",
            (interaction.channel_id,),
        )
        await interaction.response.send_message(
            "Ticket wird geschlossen. Der Kanal wird in 5 Sekunden gelöscht."
        )
        await interaction.channel.send(f"Geschlossen von {interaction.user.mention}.")
        await asyncio.sleep(5)
        await interaction.channel.delete(reason="Ticket geschlossen")


class TicketPanelView(discord.ui.View):
    def __init__(self, categories: list[dict], guild_id: int):
        super().__init__(timeout=None)
        self.add_item(TicketCategorySelect(categories, guild_id))


class TicketCategorySelect(discord.ui.Select):
    def __init__(self, categories: list[dict], guild_id: int):
        options = [
            discord.SelectOption(
                label=item["name"][:100],
                value=str(index),
                emoji=item.get("emoji") or None,
                description=(item.get("description") or "")[:45] or None,
            )
            for index, item in enumerate(categories[:20])
        ]
        super().__init__(
            placeholder="Wähle die passende Ticket-Kategorie ...",
            min_values=1, max_values=1, options=options,
            custom_id=f"lm:ticket_category_select:{guild_id}",
        )
        self.categories = categories

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message(
                "Tickets können nur auf einem Server erstellt werden.", ephemeral=True
            )
        panel = await database.fetchone(
            "SELECT * FROM ticket_panels WHERE guild_id=?", (interaction.guild_id,)
        )
        if not panel:
            return await interaction.response.send_message(
                "Das Ticketsystem wurde noch nicht eingerichtet.", ephemeral=True
            )
        try:
            selected = json.loads(panel["categories_json"])[int(self.values[0])]
        except (ValueError, IndexError, KeyError):
            return await interaction.response.send_message(
                "Diese Ticket-Kategorie ist nicht mehr verfügbar.", ephemeral=True
            )

        existing = await database.fetchone(
            "SELECT channel_id FROM tickets WHERE guild_id=? AND opener_id=? AND status='open'",
            (interaction.guild_id, interaction.user.id),
        )
        if existing and interaction.guild.get_channel(existing["channel_id"]):
            return await interaction.response.send_message(
                f"Du hast bereits ein offenes Ticket: <#{existing['channel_id']}>",
                ephemeral=True,
            )

        parent_id = selected.get("ticket_category_id") or panel["ticket_category_id"]
        role_id = selected.get("support_role_id") or panel["support_role_id"]
        parent = interaction.guild.get_channel(parent_id) if parent_id else None
        support_role = interaction.guild.get_role(role_id) if role_id else None
        if not isinstance(parent, discord.CategoryChannel) or support_role is None:
            return await interaction.response.send_message(
                "Die für diese Kategorie eingestellte Discord-Kategorie oder Support-Rolle "
                "wurde nicht gefunden. Bitte bearbeite das Ticket-Setup.",
                ephemeral=True,
            )

        prefix = discord.utils.slugify(selected.get("prefix") or "ticket")[:20] or "ticket"
        user_part = discord.utils.slugify(interaction.user.name)[:35] or str(interaction.user.id)
        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            ),
            support_role: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            ),
        }
        if interaction.guild.me:
            overwrites[interaction.guild.me] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            )
        await interaction.response.defer(ephemeral=True)
        try:
            channel = await interaction.guild.create_text_channel(
                name=f"{prefix}-{user_part}"[:95],
                category=parent,
                overwrites=overwrites,
                reason=f"Ticket von {interaction.user} ({selected['name']})",
            )
        except discord.HTTPException:
            return await interaction.followup.send(
                "Der Ticket-Kanal konnte nicht erstellt werden. Bitte prüfe die Rechte des Bots.",
                ephemeral=True,
            )
        await database.execute(
            "INSERT INTO tickets (guild_id, channel_id, opener_id) VALUES (?, ?, ?)",
            (interaction.guild_id, channel.id, interaction.user.id),
        )
        welcome = selected.get("welcome") or DEFAULT_WELCOME
        welcome = (welcome.replace("{mention}", interaction.user.mention)
                          .replace("{user}", discord.utils.escape_markdown(str(interaction.user)))
                          .replace("{category}", selected["name"]))
        embed = discord.Embed(
            title=selected["name"], description=welcome[:4000],
            color=discord.Color.blurple(),
        )
        await channel.send(
            content=support_role.mention, embed=embed, view=TicketControlView(),
            allowed_mentions=discord.AllowedMentions(roles=True, users=True),
        )
        await interaction.followup.send(
            f"Dein Ticket wurde erstellt: {channel.mention}", ephemeral=True
        )


class PanelMessageModal(discord.ui.Modal, title="Panel-Nachricht bearbeiten"):
    message = discord.ui.TextInput(
        label="Text der Ticket-Panel-Nachricht",
        style=discord.TextStyle.paragraph, max_length=4000,
        default=DEFAULT_PANEL_MESSAGE,
    )

    def __init__(self, editor: "TicketSetupView"):
        super().__init__()
        self.editor = editor
        self.message.default = editor.panel_message[:4000]

    async def on_submit(self, interaction: discord.Interaction):
        self.editor.panel_message = self.message.value
        await interaction.response.defer(ephemeral=True)
        await self.editor.refresh_main()


class CategoryWelcomeModal(discord.ui.Modal, title="Willkommensnachricht"):
    message = discord.ui.TextInput(
        label="Nachricht im neu erstellten Ticket",
        style=discord.TextStyle.paragraph, max_length=1000, required=False,
        placeholder="Willkommen {mention}! Kategorie: {category}",
    )

    def __init__(self, draft: dict):
        super().__init__()
        self.draft = draft
        self.message.default = draft.get("welcome") or DEFAULT_WELCOME

    async def on_submit(self, interaction: discord.Interaction):
        self.draft["welcome"] = self.message.value.strip()
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(
            "Willkommensnachricht für diese Kategorie gespeichert.",
            ephemeral=True,
        )


class PrefixModal(discord.ui.Modal, title="Ticket-Kanal-Prefix"):
    prefix = discord.ui.TextInput(
        label="Prefix für den Kanalnamen",
        placeholder="z. B. support oder frage",
        max_length=20,
    )

    def __init__(self, draft: dict):
        super().__init__()
        self.draft = draft
        self.prefix.default = draft.get("prefix") or "ticket"

    async def on_submit(self, interaction: discord.Interaction):
        self.draft["prefix"] = discord.utils.slugify(self.prefix.value.strip())[:20] or "ticket"
        await interaction.response.send_message(
            f"Prefix gespeichert: `{self.draft['prefix']}`", ephemeral=True
        )


class CategoryDraftView(discord.ui.View):
    """Private Zwischenseite; Kategorie wird erst durch Hinzufügen übernommen."""

    def __init__(self, editor: "TicketSetupView", draft: dict, owner_id: int):
        super().__init__(timeout=600)
        self.editor = editor
        self.draft = draft
        self.owner_id = owner_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Diese Kategorie-Einrichtung gehört einer anderen Person.", ephemeral=True
            )
            return False
        return True

    def summary(self):
        role = f"<@&{self.draft['support_role_id']}>" if self.draft.get("support_role_id") else "Standardrolle"
        parent = f"<#{self.draft['ticket_category_id']}>" if self.draft.get("ticket_category_id") else "Standardkategorie"
        return (
            f"**Name:** {self.draft['name']}\n"
            f"**Emoji:** {self.draft.get('emoji') or 'Keins'}\n"
            f"**Beschreibung:** {self.draft.get('description') or 'Keine'}\n"
            f"**Support-Rolle:** {role}\n"
            f"**Discord-Kategorie:** {parent}\n"
            f"**Kanal-Prefix:** `{self.draft.get('prefix') or 'ticket'}`"
        )

    @discord.ui.select(
        cls=discord.ui.RoleSelect,
        placeholder="Eigene Support-Rolle (optional)", min_values=0, max_values=1,
    )
    async def choose_role(self, interaction: discord.Interaction, select: discord.ui.RoleSelect):
        self.draft["support_role_id"] = select.values[0].id if select.values else None
        await interaction.response.edit_message(content=self.summary(), view=self)

    @discord.ui.select(
        cls=discord.ui.ChannelSelect,
        placeholder="Eigene Discord-Kategorie (optional)",
        channel_types=[discord.ChannelType.category], min_values=0, max_values=1,
    )
    async def choose_parent(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        self.draft["ticket_category_id"] = select.values[0].id if select.values else None
        await interaction.response.edit_message(content=self.summary(), view=self)

    @discord.ui.button(label="Prefix festlegen", style=discord.ButtonStyle.secondary, emoji="🔤")
    async def set_prefix(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(PrefixModal(self.draft))

    @discord.ui.button(label="Willkommensnachricht", style=discord.ButtonStyle.secondary, emoji="💬")
    async def set_welcome(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(CategoryWelcomeModal(self.draft))

    @discord.ui.button(label="Hinzufügen", style=discord.ButtonStyle.success, emoji="➕", row=3)
    async def add(self, interaction: discord.Interaction, button: discord.ui.Button):
        if len(self.editor.categories) >= 20:
            return await interaction.response.send_message(
                "Das Limit von 20 Kategorien ist erreicht.", ephemeral=True
            )
        self.editor.categories.append(self.draft.copy())
        await interaction.response.defer(ephemeral=True)
        await interaction.delete_original_response()
        await self.editor.refresh_main()


class CategoryBasicsModal(discord.ui.Modal, title="Ticket-Kategorie erstellen"):
    name = discord.ui.TextInput(label="Name", placeholder="z. B. Allgemeiner Support", max_length=80)
    emoji = discord.ui.TextInput(label="Emoji", placeholder="z. B. 🎫", required=False, max_length=20)
    description = discord.ui.TextInput(
        label="Beschreibung im Select-Menü (max. 45 Zeichen)",
        placeholder="Worum geht es in dieser Kategorie?",
        required=False, max_length=45,
    )

    def __init__(self, editor: "TicketSetupView"):
        super().__init__()
        self.editor = editor

    async def on_submit(self, interaction: discord.Interaction):
        if len(self.editor.categories) >= 20:
            return await interaction.response.send_message(
                "Du kannst maximal 20 Kategorien erstellen.", ephemeral=True
            )
        name = self.name.value.strip()
        if not name:
            return await interaction.response.send_message("Bitte gib einen Namen ein.", ephemeral=True)
        draft = {
            "name": name,
            "emoji": self.emoji.value.strip(),
            "description": self.description.value.strip()[:45],
            "welcome": DEFAULT_WELCOME,
            "prefix": "ticket",
            "support_role_id": None,
            "ticket_category_id": None,
        }
        view = CategoryDraftView(self.editor, draft, interaction.user.id)
        await interaction.response.send_message(
            "Prüfe die Kategorie und lege bei Bedarf eigene Rolle, Discord-Kategorie, "
            "Kanal-Prefix und Willkommensnachricht fest. Erst **Hinzufügen** übernimmt sie ins Setup.\n\n"
            + view.summary(),
            view=view, ephemeral=True,
        )


class TicketSetupView(discord.ui.View):
    def __init__(self, bot: commands.Bot, guild_id: int):
        super().__init__(timeout=900)
        self.bot = bot
        self.guild_id = guild_id
        self.parent_id: int | None = None
        self.support_role_id: int | None = None
        self.channel_id: int | None = None
        self.categories: list[dict] = []
        self.panel_message = DEFAULT_PANEL_MESSAGE
        self.setup_interaction: discord.Interaction | None = None

    def build_embed(self):
        lines = [
            f"{item.get('emoji') or '🎫'} **{i}. {item['name']}** — "
            f"{item.get('description') or 'Keine Beschreibung'}"
            for i, item in enumerate(self.categories, 1)
        ]
        embed = discord.Embed(
            title="🎟️ Ticket-System einrichten",
            description="\n".join(lines) or "Noch keine Kategorien hinzugefügt.",
            color=discord.Color.blurple(),
        )
        embed.add_field(name="Panel-Kanal", value=f"<#{self.channel_id}>" if self.channel_id else "Noch nicht ausgewählt", inline=True)
        embed.add_field(name="Standard-Ticket-Kategorie", value=f"<#{self.parent_id}>" if self.parent_id else "Noch nicht ausgewählt", inline=True)
        embed.add_field(name="Standard-Support-Rolle", value=f"<@&{self.support_role_id}>" if self.support_role_id else "Noch nicht ausgewählt", inline=True)
        embed.add_field(name="Panel-Nachricht", value=self.panel_message[:1024], inline=False)
        embed.add_field(name="Kategorien", value=f"{len(self.categories)}/20", inline=True)
        embed.set_footer(text="Kategorien hinzufügen, Nachrichten bearbeiten und anschließend veröffentlichen.")
        return embed

    async def refresh_main(self):
        if self.setup_interaction:
            await self.setup_interaction.edit_original_response(embed=self.build_embed(), view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.setup_interaction.user.id:
            await interaction.response.send_message(
                "Dieses Setup gehört einer anderen Person.", ephemeral=True
            )
            return False
        return True

    @discord.ui.select(
        cls=discord.ui.ChannelSelect,
        placeholder="Panel-Kanal auswählen", channel_types=[discord.ChannelType.text],
        min_values=1, max_values=1, row=0,
    )
    async def choose_panel_channel(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        self.channel_id = select.values[0].id
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.select(
        cls=discord.ui.ChannelSelect,
        placeholder="Standard-Kategorie für Ticket-Kanäle auswählen",
        channel_types=[discord.ChannelType.category], min_values=1, max_values=1, row=1,
    )
    async def choose_ticket_category(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        self.parent_id = select.values[0].id
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.select(
        cls=discord.ui.RoleSelect,
        placeholder="Standard-Support-Rolle auswählen", min_values=1, max_values=1, row=2,
    )
    async def choose_support_role(self, interaction: discord.Interaction, select: discord.ui.RoleSelect):
        self.support_role_id = select.values[0].id
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Ticket-Kategorien hinzufügen", style=discord.ButtonStyle.primary,
                       emoji="➕", row=3)
    async def add_category(self, interaction: discord.Interaction, button: discord.ui.Button):
        if len(self.categories) >= 20:
            return await interaction.response.send_message(
                "Das Limit von 20 Kategorien ist erreicht.", ephemeral=True
            )
        await interaction.response.send_modal(CategoryBasicsModal(self))

    @discord.ui.button(label="Panel-Nachricht bearbeiten", style=discord.ButtonStyle.secondary,
                       emoji="✏️", row=3)
    async def edit_panel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(PanelMessageModal(self))

    @discord.ui.button(label="Letzte Kategorie entfernen", style=discord.ButtonStyle.secondary,
                       emoji="➖", row=3)
    async def remove_category(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.categories:
            self.categories.pop()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Speichern und Veröffentlichen", style=discord.ButtonStyle.success,
                       emoji="💾", row=4)
    async def publish(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.channel_id or not self.parent_id or not self.support_role_id:
            return await interaction.response.send_message(
                "Wähle oben zuerst den Panel-Kanal, die Standard-Ticket-Kategorie und die Support-Rolle aus.",
                ephemeral=True,
            )
        if not self.categories:
            return await interaction.response.send_message(
                "Füge zuerst mindestens eine Kategorie hinzu.", ephemeral=True
            )
        await database.execute(
            """
            INSERT INTO ticket_panels
                (guild_id, ticket_category_id, support_role_id, panel_channel_id,
                 panel_message, categories_json)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET
                ticket_category_id=excluded.ticket_category_id,
                support_role_id=excluded.support_role_id,
                panel_channel_id=excluded.panel_channel_id,
                panel_message=excluded.panel_message,
                categories_json=excluded.categories_json
            """,
            (self.guild_id, self.parent_id, self.support_role_id, self.channel_id,
             self.panel_message, json.dumps(self.categories, ensure_ascii=False)),
        )
        channel = interaction.guild.get_channel(self.channel_id)
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message(
                "Der Panel-Kanal wurde nicht gefunden. Bitte Setup erneut starten.", ephemeral=True
            )
        panel_embed = discord.Embed(
            title="🎟️ Support-Center", description=self.panel_message,
            color=discord.Color.blurple(),
        )
        view = TicketPanelView(self.categories, self.guild_id)
        message = await channel.send(embed=panel_embed, view=view)
        self.bot.add_view(view, message_id=message.id)
        await interaction.response.edit_message(
            content=f"✅ Ticket-Panel wurde in {channel.mention} veröffentlicht.",
            embed=None, view=None,
        )
        self.stop()


class Tickets(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="ticket_setup",
                          description="Richtet das Ticket-System mit bis zu 20 Kategorien ein.")
    @app_commands.checks.has_permissions(administrator=True)
    async def ticket_setup(self, interaction: discord.Interaction):
        editor = TicketSetupView(self.bot, interaction.guild_id)
        await interaction.response.send_message(
            embed=editor.build_embed(), view=editor, ephemeral=True,
        )
        editor.setup_interaction = interaction


async def setup(bot: commands.Bot):
    await bot.add_cog(Tickets(bot))
    bot.add_view(TicketControlView())
    panels = await database.fetchall("SELECT * FROM ticket_panels")
    for panel in panels:
        bot.add_view(
            TicketPanelView(json.loads(panel["categories_json"]), panel["guild_id"])
        )
