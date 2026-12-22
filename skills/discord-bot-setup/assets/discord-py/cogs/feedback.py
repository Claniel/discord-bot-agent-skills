import logging

import discord
from discord import app_commands
from discord.ext import commands

log = logging.getLogger("bot.feedback")


class FeedbackForm(discord.ui.Modal, title="Your feedback"):
    topic = discord.ui.Label(
        text="Topic",
        component=discord.ui.Select(
            custom_id="topic",
            options=[discord.SelectOption(label="Bug", value="bug"), discord.SelectOption(label="Idea", value="idea")],
        ),
    )
    message = discord.ui.Label(
        text="Message",
        description="What should we know?",
        component=discord.ui.TextInput(custom_id="message", style=discord.TextStyle.paragraph, max_length=1000),
    )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        topic, message = self.topic.component.values[0], self.message.component.value
        log.info("feedback (%s) from %s, %d characters", topic, interaction.user.id, len(message))
        await interaction.response.send_message(f"Thank you! Saved as {topic}.", ephemeral=True)


class Feedback(commands.Cog):
    @app_commands.command(description="Send feedback with a form")
    async def feedback(self, interaction: discord.Interaction) -> None:
        # A modal must be the first answer, you cannot defer before it.
        await interaction.response.send_modal(FeedbackForm())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Feedback())
