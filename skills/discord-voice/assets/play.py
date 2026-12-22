"""A /play command for the discord.py template: copy to cogs/play.py and add "cogs.play" to EXTENSIONS in bot.py.
Needs: pip install "discord.py[voice]", FFmpeg, and intents.voice_states = True in bot.py."""
import logging
import os
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

FOLDER = Path(os.environ.get("SOUNDS_DIR", "sounds"))
log = logging.getLogger("bot.play")


def make_source(file: Path) -> discord.AudioSource:
    # copy: files with Opus inside go to Discord as they are. Everything else FFmpeg turns into Opus.
    return discord.FFmpegOpusAudio(file, codec="copy" if file.suffix in (".ogg", ".opus") else None)


class Play(commands.Cog):
    @app_commands.command(description="Play a sound file in your voice channel")
    @app_commands.describe(file="Name of a file in the sounds folder")
    @app_commands.guild_only()
    async def play(self, interaction: discord.Interaction, file: str) -> None:
        voice = interaction.user.voice
        if not voice or not voice.channel:
            await interaction.response.send_message("Join a voice channel first.", ephemeral=True)
            return
        path = FOLDER / Path(file).name  # name: no ../ tricks
        if not path.is_file():
            await interaction.response.send_message("I do not have that file.", ephemeral=True)
            return

        await interaction.response.defer()
        client = interaction.guild.voice_client
        try:
            if client:
                await client.move_to(voice.channel)
                client.stop()
            else:
                client = await voice.channel.connect(timeout=20, self_deaf=True)
        except (TimeoutError, discord.ClientException):
            log.exception("voice connection failed")
            await interaction.edit_original_response(content="I could not connect. Is outgoing UDP blocked, or do I lack the Connect permission?")
            return

        loop = interaction.client.loop

        def finished(error: Exception | None) -> None:  # runs in another thread
            if error:
                log.error("player", exc_info=error)
            loop.call_soon_threadsafe(lambda: loop.create_task(client.disconnect()))

        client.play(make_source(path), after=finished)
        await interaction.edit_original_response(content=f"Playing {path.name}")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Play())
