import re

import discord
from discord import app_commands
from discord.ext import commands


class Again(discord.ui.DynamicItem[discord.ui.Button], template=r"ping:(?P<count>\d+)"):
    """The count travels in the custom_id, so the button still works after a restart."""

    def __init__(self, count: int) -> None:
        super().__init__(discord.ui.Button(label="Again", style=discord.ButtonStyle.primary, custom_id=f"ping:{count}"))
        self.count = count

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str]) -> "Again":
        return cls(int(match["count"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(content=f"Pong number {self.count}!", view=again(self.count + 1))


def again(count: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(Again(count))
    return view


class Ping(commands.Cog):
    @app_commands.command(description="Check that the bot answers")
    async def ping(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message("Pong!", view=again(2))


async def setup(bot: commands.Bot) -> None:
    bot.add_dynamic_items(Again)
    await bot.add_cog(Ping())
