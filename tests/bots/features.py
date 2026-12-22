"""Uses as many features of the API as possible, to test the fake Discord with the real library.
tests/bots/features.js does the same with discord.js, both have to pass tests/e2e/features.scenario."""
import io
import os
from datetime import timedelta

import discord
from discord import app_commands, ui

intents = discord.Intents(guilds=True, guild_messages=True, message_content=True, members=True, guild_reactions=True)
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)


@tree.command()
@app_commands.choices(color=[app_commands.Choice(name="Red", value="r"), app_commands.Choice(name="Blue", value="b")])
async def options(i: discord.Interaction, text: app_commands.Range[str, None, 10], number: app_commands.Range[int, 1, 5] = None,
                  flag: bool = None, color: str = None):
    js = {None: "null", True: "true", False: "false"}
    await i.response.send_message(f"text={text} number={js.get(number, number) if number is None else number} flag={js[flag]} color={color or 'null'}")


@tree.command()
async def things(i: discord.Interaction, user: discord.Member, channel: discord.TextChannel, role: discord.Role, file: discord.Attachment):
    await i.response.send_message(f"{user.display_name} {channel.name} {role.name} {file.filename}")

config = app_commands.Group(name="config", description="config")
log = app_commands.Group(name="log", description="log", parent=config)


@config.command()
async def show(i: discord.Interaction):
    await i.response.send_message("config is empty")


@log.command(name="set")
async def log_set(i: discord.Interaction, channel: discord.TextChannel):
    await i.response.send_message(f"log goes to {channel.name}")

tree.add_command(config)


class Selects(ui.View):
    @ui.select(custom_id="pet", placeholder="Pet", max_values=2, options=[discord.SelectOption(label="Cat", value="c"), discord.SelectOption(label="Dog", value="d")])
    async def pet(self, i, select):
        await i.response.edit_message(content=f"pets {'+'.join(select.values)}", view=None)

    @ui.select(cls=ui.UserSelect, custom_id="users", placeholder="User")
    async def user(self, i, select):
        await i.response.send_message(f"user {select.values[0].display_name}")

    @ui.select(cls=ui.RoleSelect, custom_id="roles", placeholder="Role")
    async def role(self, i, select):
        await i.response.send_message(f"role {select.values[0].name}")

    @ui.select(cls=ui.ChannelSelect, custom_id="channels", placeholder="Channel")
    async def channel(self, i, select):
        await i.response.send_message(f"channel {select.values[0].name}")

    @ui.button(custom_id="off", label="Off", disabled=True)
    async def off(self, i, button):
        pass


@tree.command()
async def selects(i: discord.Interaction):
    view = Selects()
    view.add_item(ui.Button(label="Site", url="https://example.com"))
    await i.response.send_message("choose", view=view)


class Buy(ui.Button):
    def __init__(self):
        super().__init__(label="Buy", custom_id="buy", style=discord.ButtonStyle.success)

    async def callback(self, i):
        await i.response.defer()
        await i.followup.send("bought")


@tree.command()
async def v2(i: discord.Interaction):
    view = ui.LayoutView()
    view.add_item(ui.Container(ui.TextDisplay("# Shop"), ui.Section(ui.TextDisplay("One apple"), accessory=Buy()), accent_color=0x55ddaa))
    await i.response.send_message(view=view)


class Form(ui.Modal, title="Sign up"):
    name = ui.Label(text="Name", component=ui.TextInput(custom_id="name", min_length=2))
    team = ui.Label(text="Team", component=ui.RadioGroup(custom_id="team", options=[
        discord.RadioGroupOption(label="Red", value="r"), discord.RadioGroupOption(label="Blue", value="b")]))
    friend = ui.Label(text="Friend", component=ui.UserSelect(custom_id="friend", required=False, min_values=0))
    rules = ui.Label(text="Rules", component=ui.Checkbox(custom_id="rules"))
    picture = ui.Label(text="Picture", component=ui.FileUpload(custom_id="picture", required=False, min_values=0))

    async def on_submit(self, i):
        friend = self.friend.component.values
        await i.response.send_message(f"{self.name.component.value} in {self.team.component.value} with {friend[0].display_name if friend else 'nobody'}, "
                                      f"rules {str(self.rules.component.value).lower()}, files {len(self.picture.component.values)}")


@tree.command()
async def form(i: discord.Interaction):
    await i.response.send_modal(Form())


@tree.command()
async def embed(i: discord.Interaction):
    card = discord.Embed(title="Report")
    card.add_field(name="Cats", value="7")
    await i.response.send_message(embed=card, file=discord.File(io.BytesIO(b"hello"), "report.txt"))


@tree.command()
async def follow(i: discord.Interaction):
    await i.response.defer(ephemeral=True)
    await i.edit_original_response(content="working")
    await i.followup.send("done", ephemeral=True)
    shown = await i.original_response()
    await i.edit_original_response(content=f"{shown.content}, finished")


@tree.command()
async def send(i: discord.Interaction):
    await i.response.send_message("sending")
    message = await i.channel.send("hello channel")
    await message.add_reaction("👍")
    message = await message.edit(content="hello again")
    thread = await message.create_thread(name="Talk")
    await thread.send("first")
    await message.delete()
    response = await i.original_response()
    await i.user.send(f"copy of {response.content}")


@tree.command()
@app_commands.default_permissions(moderate_members=True)
async def mod(i: discord.Interaction, do: str, user: discord.Member):
    try:
        if do == "timeout":
            await user.timeout(timedelta(minutes=1), reason="test")
        if do == "role":
            await user.add_roles(discord.Object(900000000000000401))
        if do == "admin":
            await user.add_roles(discord.Object(900000000000000403))
        if do == "kick":
            await user.kick()
        await i.response.send_message(f"{do} done")
    except discord.HTTPException as error:
        await i.response.send_message(f"cannot do that: {error.code}")


@tree.context_menu(name="Who is this")
async def who(i: discord.Interaction, user: discord.Member):
    await i.response.send_message(f"That is {user.display_name}")


@tree.context_menu(name="Count letters")
async def count(i: discord.Interaction, message: discord.Message):
    await i.response.send_message(f"{len(message.content)} letters")


@client.event
async def on_message(message):
    if not message.author.bot and message.content == "!ping":
        await message.reply("pong")


@client.event
async def on_member_join(member):
    await member.guild.system_channel.send(f"Welcome {member.display_name}")


@client.event
async def on_raw_reaction_add(event):
    await client.get_channel(event.channel_id).send(f"{event.member.display_name} likes it {event.emoji}")


@client.event
async def setup_hook():
    await tree.sync()

client.run(os.environ["DISCORD_TOKEN"])
