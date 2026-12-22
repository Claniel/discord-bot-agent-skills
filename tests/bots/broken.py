"""One small bot per classic mistake. Pick one with BUG=name. Used by the tests and to record the error doctor fixtures."""
import asyncio
import os

import discord
from discord import app_commands
from discord.http import Route

bug = os.environ.get("BUG")
intents = discord.Intents(guilds=True, message_content=bug == "privileged")


async def late(i):
    await asyncio.sleep(3.3)
    await i.response.send_message("too late")


async def twice(i):
    await i.response.send_message("first")
    route = Route("POST", "/interactions/{interaction_id}/{token}/callback", interaction_id=i.id, token=i.token)
    await i.client.http.request(route, json={"type": 4, "data": {"content": "second"}})


async def replied(i):
    await i.response.send_message("first")
    await i.response.send_message("second")


async def notreplied(i):
    await i.edit_original_response(content="nothing to edit")


async def forbidden(i):
    await i.guild.ban(discord.Object(900000000000000202))


async def access(i):
    await i.client.http.send_message(900000000000000302, params=discord.http.handle_message_parameters(content="hello staff"))


async def body(i):
    embed = discord.Embed(title="x" * 300)
    embed.add_field(name="", value="empty name")
    await i.response.send_message(embed=embed)


async def customid(i):
    view = discord.ui.View()
    view.add_item(discord.ui.Button(label="Same", custom_id="same"))
    view.add_item(discord.ui.Button(label="Same", custom_id="same"))
    await i.response.send_message("two", view=view)


async def empty(i):
    await i.response.send_message("")


async def silent(i):
    pass


class Client(discord.Client):
    async def setup_hook(self):
        if bug in ("nocommand", "privileged"):
            return
        tree = app_commands.CommandTree(self)
        guild = discord.Object(int(os.environ["GUILD_ID"]))

        @tree.command(name="go", description="Do it", guild=guild)
        async def go(interaction: discord.Interaction):
            await globals()[bug](interaction)
        await tree.sync(guild=guild)
        if bug == "notintree":      # registered at Discord, but this process does not know it
            tree.clear_commands(guild=guild)

    async def on_ready(self):
        print("online")


client = discord.Client() if bug == "nointents" else Client(intents=intents)
client.run(None if bug == "notoken" else os.environ["DISCORD_TOKEN"])
