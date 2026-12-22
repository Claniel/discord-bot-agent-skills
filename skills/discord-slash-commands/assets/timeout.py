"""A /timeout command for the discord.py template: copy to cogs/timeout.py and add "cogs.timeout" to EXTENSIONS in bot.py.
Shows typed options with limits, choices, default permissions and the checks a moderation command needs."""
from datetime import timedelta
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands


class Timeout(commands.Cog):
    @app_commands.command(description="Stop a member from writing for a while")
    @app_commands.describe(member="Who", minutes="How long", reason="Shown in the audit log")
    @app_commands.choices(minutes=[app_commands.Choice(name=n, value=v) for n, v in (("10 minutes", 10), ("1 hour", 60), ("1 day", 1440))])
    # Hides the command from everybody else. Server admins can change it in Server Settings > Integrations.
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def timeout(self, interaction: discord.Interaction, member: discord.Member, minutes: int,
                      reason: Optional[app_commands.Range[str, 1, 300]] = None) -> None:
        guild, user = interaction.guild, interaction.user

        async def refuse(text: str) -> None:
            await interaction.response.send_message(text, ephemeral=True)

        if member == user:
            return await refuse("You cannot time out yourself.")
        # The bot acts with its own permissions, so check that the user is above the target too.
        if user.id != guild.owner_id and user.top_role <= member.top_role:
            return await refuse("This member has the same role as you or a higher one.")
        me = guild.me
        if member.id == guild.owner_id or member.guild_permissions.administrator or not me.guild_permissions.moderate_members or me.top_role <= member.top_role:
            return await refuse("I cannot do that. My role must be above theirs and needs Timeout Members.")

        await member.timeout(timedelta(minutes=minutes), reason=f"{reason or 'no reason given'} (by {user.name})")
        await interaction.response.send_message(f"{member.mention} cannot write for {minutes} minutes.", allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Timeout())
