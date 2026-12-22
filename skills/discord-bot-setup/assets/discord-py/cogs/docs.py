import discord
from discord import app_commands
from discord.ext import commands

PAGES = {
    "Intents": "https://discord.com/developers/docs/events/gateway#gateway-intents",
    "Permissions": "https://discord.com/developers/docs/topics/permissions",
    "Rate limits": "https://discord.com/developers/docs/topics/rate-limits",
    "Slash commands": "https://discord.com/developers/docs/interactions/application-commands",
}


class Docs(commands.Cog):
    @app_commands.command(description="Find a page in the Discord developer docs")
    @app_commands.describe(page="Start typing")
    async def docs(self, interaction: discord.Interaction, page: str) -> None:
        # Answer within 3 seconds or defer. Deferring gives you 15 minutes for slow work.
        await interaction.response.defer()
        # Autocomplete is only a suggestion, users can send anything.
        await interaction.edit_original_response(content=PAGES.get(page, "I do not know that page."))

    @docs.autocomplete("page")
    async def docs_page(self, interaction: discord.Interaction, typed: str) -> list[app_commands.Choice[str]]:
        found = [name for name in PAGES if typed.lower() in name.lower()]
        return [app_commands.Choice(name=name, value=name) for name in found[:25]]  # 25 is the limit


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Docs())
