import asyncio
import logging
import os
import signal
import sys

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

EXTENSIONS = ("cogs.docs", "cogs.feedback", "cogs.ping")  # add new cog files here
log = logging.getLogger("bot")


class Bot(commands.Bot):
    def __init__(self) -> None:
        # Slash commands, buttons and modals need no other intent. Add more only when you listen to their events.
        intents = discord.Intents.none()
        intents.guilds = True
        super().__init__(command_prefix=commands.when_mentioned, intents=intents, help_command=None)

    async def setup_hook(self) -> None:
        for name in EXTENSIONS:
            await self.load_extension(name)
        self.tree.on_error = self.on_command_error_answer

    async def on_ready(self) -> None:
        log.info("Online as %s in %d server(s)", self.user, len(self.guilds))

    async def on_command_error_answer(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        log.error("Command failed", exc_info=error)
        text = "Something went wrong. Please try again."
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)


async def deploy(bot: Bot, token: str, guild_id: str) -> None:
    """Register the slash commands. Run after you add or change one: python bot.py deploy"""
    async with bot:
        await bot.login(token)  # runs setup_hook, does not go online
        guild = discord.Object(int(guild_id)) if guild_id else None
        if guild:
            bot.tree.copy_global_to(guild=guild)
        done = await bot.tree.sync(guild=guild)
        log.info("Registered %d command(s) %s", len(done), f"in server {guild_id}" if guild else "for every server")


async def run(bot: Bot, token: str) -> None:
    # Log out cleanly when Docker or systemd stops the bot (Ctrl+C already works).
    if sys.platform != "win32":
        loop = asyncio.get_running_loop()
        loop.add_signal_handler(signal.SIGTERM, lambda: loop.create_task(bot.close()))
    async with bot:
        await bot.start(token)


def main() -> None:
    load_dotenv()
    discord.utils.setup_logging(level=logging.INFO)
    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        sys.exit("DISCORD_TOKEN is missing. Copy .env.example to .env and fill it in.")
    job = deploy(Bot(), token, os.environ.get("GUILD_ID", "")) if sys.argv[1:] == ["deploy"] else run(Bot(), token)
    try:
        asyncio.run(job)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
