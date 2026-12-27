import json

import discord
from discord import app_commands
from discord.ext import commands

from .. import database


class TicketPanelView(discord.ui.View):
    """Persistentes Ticket-Panel mit bis zu 20 auswählbaren Kategorien."""

    def __init__(self, categories: list[dict], guild_id: int):
        super().__init__(timeout=None)
        self.add_item(TicketCategorySelect(categories, guild_id))


class TicketCategorySelect(discord.ui.Select):
    def __init__(self, categories: list[dict], guild_id: int):
        options = [
            discord.SelectOption(
                label=item["name"][:100],
                value=str(index),
                emoji=item["emoji"] or None,
                description=(item.get("description") or "")[:100] or None,
            )
            for index, item in enumerate(categories[:20])
        ]
        super().__init__(
            placeholder="Wähle die passende Ticket-Kategorie ...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id=f"lm:ticket_category_select:{guild_id}",
        )
        self.categories = categories

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message(
                "Tickets können nur auf einem Server erstellt werden.", ephemeral=True
            )

        cfg = await database.fetchone(
            "SELECT * FROM ticket_panels WHERE guild_id=?",
            (interaction.guild_id,),
        )
        if not cfg:
            return await interaction.response.send_message(
                "Das Ticketsystem wurde noch nicht eingerichtet.", ephemeral=True
            )

        categories = json.loads(cfg["categories_json"])
        try:
            selected = categories[int(self.values[0])]
        except (ValueError, IndexError):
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

        parent = interaction.guild.get_channel(cfg["ticket_category_id"])
        support_role = interaction.guild.get_role(cfg["ticket_support_role_id"])
        if not isinstance(parent, discord.CategoryChannel) or support_role is None:
            return await interaction.response.send_message(
                "Die Ticket-Kategorie oder Support-Rolle wurde gelöscht. Bitte führe /ticket_setup erneut aus.",
                ephemeral=True,
            )

        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            ),
            support_role: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            ),
        }
        safe_name = discord.utils.slugify(selected["name"])[:35] or "ticket"
        channel = await interaction.guild.create_text_channel(
            name=f"{safe_name}-{interaction.user.name}".lower()[:90],
            category=parent,
            overwrites=overwrites,
            reason=f"Ticket von {interaction.user} ({selected['name']})",
        )
        await database.execute(
            "INSERT INTO tickets (guild_id, channel_id, opener_id) VALUES (?, ?, ?)",
            (interaction.guild_id, channel.id, interaction.user.id),
        )

        welcome = selected.get("welcome") or (
            f"Willkommen {interaction.user.mention}! Bitte beschreibe dein Anliegen. "
            "Unser Team meldet sich so bald wie möglich."
        )
        welcome = welcome.replace("{mention}", interaction.user.mention)
        welcome = welcome.replace("{user}", discord.utils.escape_markdown(str(interaction.user)))
        welcome = welcome.replace("{category}", selected["name"])
        embed = discord.Embed(
            title=selected["name"],
            description=welcome[:4000],
            color=discord.Color.blurple(),
        )
        await channel.send(
            content=support_role.mention,
            embed=embed,
            view=TicketControlView(),
            allowed_mentions=discord.AllowedMentions(roles=True, users=True),
        )
        await interaction.response.send_message(
            f"Dein Ticket wurde erstellt: {channel.mention}", ephemeral=True
        )


class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Ticket schließen",
        style=discord.ButtonStyle.danger,
        emoji="🔒",
        custom_id="lm:ticket_close",
    )
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        row = await database.fetchone(
            "SELECT * FROM tickets WHERE channel_id=? AND status='open'",
            (interaction.channel_id,),
        )
        if not row:
            return await interaction.response.send_message(
                "Dieses Ticket ist nicht als offen registriert.", ephemeral=True
            )
        cfg = await database.fetchone(
            "SELECT support_role_id FROM ticket_panels WHERE guild_id=?",
            (interaction.guild_id,),
        )
        support_role = (
            interaction.guild.get_role(cfg["support_role_id"]) if cfg else None
        )
        is_opener = interaction.user.id == row["opener_id"]
        is_support = support_role and support_role in interaction.user.roles
        if not (is_opener or is_support or interaction.user.guild_permissions.manage_channels):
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
        import asyncio
        await asyncio.sleep(5)
        await interaction.channel.delete(reason="Ticket geschlossen")


class CategoryModal(discord.ui.Modal):
    def __init__(self, editor: "TicketSetupView"):
        super().__init__(title="Ticket-Kategorie hinzufügen")
        self.editor = editor
        self.name_input = discord.ui.TextInput(
            label="Name der Kategorie",
            placeholder="z. B. Allgemeiner Support",
            max_length=80,
        )
        self.emoji_input = discord.ui.TextInput(
            label="Emoji",
            placeholder="z. B. 🎫",
            required=False,
            max_length=20,
        )
        self.description_input = discord.ui.TextInput(
            label="Kurzbeschreibung (optional)",
            required=False,
            max_length=100,
        )
        self.welcome_input = discord.ui.TextInput(
            label="Willkommensnachricht im Ticket",
            placeholder="Willkommen {mention}! Wie können wir helfen?",
            style=discord.TextStyle.paragraph,
            required=False,
            max_length=1000,
        )
        for field in (
            self.name_input, self.emoji_input, self.description_input, self.welcome_input
        ):
            self.add_item(field)

    async def on_submit(self, interaction: discord.Interaction):
        if len(self.editor.categories) >= 20:
            return await interaction.response.send_message(
                "Du kannst maximal 20 Ticket-Kategorien anlegen.", ephemeral=True
            )
        name = self.name_input.value.strip()
        if not name:
            return await interaction.response.send_message(
                "Der Kategoriename darf nicht leer sein.", ephemeral=True
            )
        self.editor.categories.append({
            "name": name,
            "emoji": self.emoji_input.value.strip(),
            "description": self.description_input.value.strip(),
            "welcome": self.welcome_input.value.strip(),
        })
        await self.editor.refresh(interaction)


class PanelMessageModal(discord.ui.Modal):
    def __init__(self, editor: "TicketSetupView"):
        super().__init__(title="Panel-Nachricht bearbeiten")
        self.editor = editor
        self.message_input = discord.ui.TextInput(
            label="Nachricht über dem Select-Menü",
            placeholder="Wähle unten eine Kategorie aus, um ein Ticket zu öffnen.",
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=4000,
            default=editor.panel_message[:4000] or (
                "Wähle unten eine Kategorie aus, um ein Ticket zu öffnen."
            ),
        )
        self.add_item(self.message_input)

    async def on_submit(self, interaction: discord.Interaction):
        self.editor.panel_message = self.message_input.value
        await self.editor.refresh(interaction)


class TicketSetupView(discord.ui.View):
    def __init__(
        self,
        bot: commands.Bot,
        guild_id: int,
        parent_id: int,
        support_role_id: int,
        channel_id: int,
    ):
        super().__init__(timeout=900)
        self.bot = bot
        self.guild_id = guild_id
        self.parent_id = parent_id
        self.support_role_id = support_role_id
        self.channel_id = channel_id
        self.categories: list[dict] = []
        self.panel_message = "Wähle unten eine Kategorie aus, um ein Ticket zu öffnen."
        self.setup_interaction: discord.Interaction | None = None

    def build_embed(self) -> discord.Embed:
        lines = []
        for index, item in enumerate(self.categories, start=1):
            lines.append(f"{item['emoji'] or '🎫'} **{index}. {item['name']}**")
        description = "\n".join(lines) or "Noch keine Kategorien hinzugefügt."
        description += f"\n\n**Kategorien:** {len(self.categories)}/20"
        embed = discord.Embed(
            title="🎟️ Ticket-System einrichten",
            description=description,
            color=discord.Color.blurple(),
        )
        embed.add_field(
            name="Panel-Nachricht",
            value=self.panel_message[:1024],
            inline=False,
        )
        embed.set_footer(
            text="Füge Kategorien hinzu, passe die Panel-Nachricht an und veröffentliche das Panel."
        )
        return embed

    async def refresh(self, interaction: discord.Interaction):
        # Modal-Submit-Interaktionen besitzen keine normale Komponenten-Nachricht;
        # deshalb wird die ursprüngliche ephemere Setup-Nachricht bearbeitet.
        if interaction.type == discord.InteractionType.modal_submit:
            await interaction.response.defer()
            if self.setup_interaction:
                await self.setup_interaction.edit_original_response(
                    embed=self.build_embed(), view=self
                )
        else:
            await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Kategorie hinzufügen", style=discord.ButtonStyle.primary, emoji="➕")
    async def add_category(self, interaction: discord.Interaction, button: discord.ui.Button):
        if len(self.categories) >= 20:
            return await interaction.response.send_message(
                "Das Limit von 20 Kategorien ist erreicht.", ephemeral=True
            )
        await interaction.response.send_modal(CategoryModal(self))

    @discord.ui.button(label="Panel-Nachricht bearbeiten", style=discord.ButtonStyle.secondary, emoji="✏️")
    async def edit_panel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(PanelMessageModal(self))

    @discord.ui.button(label="Letzte Kategorie entfernen", style=discord.ButtonStyle.secondary, emoji="➖")
    async def remove_category(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.categories:
            self.categories.pop()
        await self.refresh(interaction)

    @discord.ui.button(
        label="Speichern und Veröffentlichen",
        style=discord.ButtonStyle.success,
        emoji="💾",
        row=1,
    )
    async def publish(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.categories:
            return await interaction.response.send_message(
                "Füge zuerst mindestens eine Ticket-Kategorie hinzu.", ephemeral=True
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
            (
                self.guild_id,
                self.parent_id,
                self.support_role_id,
                self.channel_id,
                self.panel_message,
                json.dumps(self.categories, ensure_ascii=False),
            ),
        )
        channel = interaction.guild.get_channel(self.channel_id)
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message(
                "Der Zielkanal wurde nicht gefunden. Bitte starte /ticket_setup erneut.",
                ephemeral=True,
            )
        panel = discord.Embed(
            title="🎟️ Support-Center",
            description=self.panel_message,
            color=discord.Color.blurple(),
        )
        view = TicketPanelView(self.categories, self.guild_id)
        message = await channel.send(embed=panel, view=view)
        self.bot.add_view(view, message_id=message.id)
        await interaction.response.edit_message(
            content=f"✅ Ticket-Panel wurde in {channel.mention} veröffentlicht.",
            embed=None,
            view=None,
        )
        self.stop()


class Tickets(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="ticket_setup",
        description="Richtet das Ticket-System mit bis zu 20 Kategorien ein.",
    )
    @app_commands.describe(
        ticket_kategorie="Discord-Kategorie, in der neue Ticket-Kanäle erstellt werden",
        support_rolle="Rolle, die Zugriff auf die Tickets erhält",
        panel_kanal="Textkanal, in dem das Ticket-Panel veröffentlicht wird",
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def ticket_setup(
        self,
        interaction: discord.Interaction,
        ticket_kategorie: discord.CategoryChannel,
        support_rolle: discord.Role,
        panel_kanal: discord.TextChannel,
    ):
        editor = TicketSetupView(
            self.bot,
            interaction.guild_id,
            ticket_kategorie.id,
            support_rolle.id,
            panel_kanal.id,
        )
        await interaction.response.send_message(
            embed=editor.build_embed(),
            view=editor,
            ephemeral=True,
        )
        editor.setup_interaction = interaction


async def setup(bot: commands.Bot):
    await bot.add_cog(Tickets(bot))
    bot.add_view(TicketControlView())
    # Bereits veröffentlichte Select-Menüs nach einem Neustart wieder aktivieren.
    panels = await database.fetchall("SELECT * FROM ticket_panels")
    for panel in panels:
        categories = json.loads(panel["categories_json"])
        bot.add_view(TicketPanelView(categories, panel["guild_id"]))
