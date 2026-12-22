"""A small shop with Components V2 for the discord.py template: copy to cogs/shop.py and add "cogs.shop" to EXTENSIONS in bot.py."""
import re

import discord
from discord import app_commands, ui
from discord.ext import commands

ITEMS = {"apple": ("Apple", 3), "bread": ("Bread", 5), "cake": ("Cake", 12)}


class ShopButton(ui.DynamicItem[ui.Button], template=r"shop:(?P<action>buy|less|more):(?P<item>\w+):(?P<amount>\d+)"):
    """Everything the next click needs is in the custom_id, so the buttons still work after a restart."""

    def __init__(self, action: str, item: str, amount: int, **look) -> None:
        super().__init__(ui.Button(custom_id=f"shop:{action}:{item}:{amount}", **look))
        self.action, self.item_id, self.amount = action, item, amount

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: ui.Button, match: re.Match[str]) -> "ShopButton":
        return cls(match["action"], match["item"], int(match["amount"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        if self.action == "buy":
            await interaction.response.send_message(f"You bought {self.amount} {self.item_id}.", ephemeral=True)
        else:
            await interaction.response.edit_message(view=page(self.item_id, self.amount + (1 if self.action == "more" else -1)))


class ShopSelect(ui.DynamicItem[ui.Select], template=r"shop:pick"):
    def __init__(self, chosen: str = "") -> None:
        options = [discord.SelectOption(label=label, value=key, description=f"{price} coins", default=key == chosen) for key, (label, price) in ITEMS.items()]
        super().__init__(ui.Select(custom_id="shop:pick", placeholder="Choose something", options=options))

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: ui.Select, match: re.Match[str]) -> "ShopSelect":
        return cls()

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(view=page(interaction.data["values"][0], 1))


def page(item: str, amount: int) -> ui.LayoutView:
    label, price = ITEMS[item]
    # A LayoutView sets the Components V2 flag. No "content" and no "embed" next to it, all text goes into Text Displays.
    view = ui.LayoutView(timeout=None)
    view.add_item(ui.Container(
        ui.TextDisplay("## Shop"),
        ui.Section(ui.TextDisplay(f"**{label}**"), ui.TextDisplay(f"{amount} for {amount * price} coins"),
                   accessory=ShopButton("buy", item, amount, label="Buy", style=discord.ButtonStyle.success)),
        ui.Separator(),
        ui.ActionRow(ShopSelect(item)),
        ui.ActionRow(ShopButton("less", item, amount, label="Less", disabled=amount <= 1), ShopButton("more", item, amount, label="More", disabled=amount >= 10)),
        accent_color=0x3FB68B,
    ))
    return view


class Shop(commands.Cog):
    @app_commands.command(description="Open the shop")
    async def shop(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(view=page("apple", 1))


async def setup(bot: commands.Bot) -> None:
    bot.add_dynamic_items(ShopButton, ShopSelect)
    await bot.add_cog(Shop())
