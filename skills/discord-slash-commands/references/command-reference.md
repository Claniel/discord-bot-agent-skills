# Command reference

## Limits

| What | Limit |
|---|---|
| Commands per app | 100 slash, 15 user menu, 15 message menu, counted globally and again per server |
| New commands | 200 per day and server |
| Name | 1 to 32 characters, lower case, letters, digits, `-` and `_`. Menu commands may have spaces and capitals |
| Description | 1 to 100 characters. Menu commands have none |
| Options | 25 per command or subcommand |
| Choices and autocomplete answers | 25 |
| All text of one command | 8000 characters |
| String option | up to 6000 characters |

`scripts/check_payload.py commands` checks all of them. The numbers are in `scripts/limits.json`,
generated from the official docs.

## Subcommands

`/config show` and `/config log set`: a command has either normal options or subcommands. One level of
groups is possible, not more. The base command itself can then no longer be used.

```js
new SlashCommandBuilder().setName('config').setDescription('Settings')
  .addSubcommand((s) => s.setName('show').setDescription('Show the settings'))
  .addSubcommandGroup((g) => g.setName('log').setDescription('Log channel')
    .addSubcommand((s) => s.setName('set').setDescription('Choose the channel')
      .addChannelOption((o) => o.setName('channel').setDescription('Where').setRequired(true))));
// interaction.options.getSubcommandGroup() is null without a group, getSubcommand() is 'show' or 'set'
```

```python
config = app_commands.Group(name="config", description="Settings")
log = app_commands.Group(name="log", description="Log channel", parent=config)

@log.command(name="set", description="Choose the channel")
async def log_set(interaction: discord.Interaction, channel: discord.TextChannel): ...

bot.tree.add_command(config)
```

## Context menu commands

Right click on a user or a message > Apps. A message command gets the full text of the message, also
without the Message Content intent, so it often replaces a privileged intent.

```js
new ContextMenuCommandBuilder().setName('Report message').setType(ApplicationCommandType.Message);
// interaction.isMessageContextMenuCommand(), interaction.targetMessage
```

```python
@bot.tree.context_menu(name="Report message")
async def report(interaction: discord.Interaction, message: discord.Message): ...
```

In discord.py context menus cannot be inside a cog class, add them in the cog's `__init__` with
`app_commands.ContextMenu(name=..., callback=self.report)`.

## Where a command works

* `contexts`: `0` servers, `1` direct messages with the bot, `2` other private chats.
* `integration_types`: `0` installed to a server, `1` installed to a user account. User installed commands
  work in every server the user is in. There, at most 5 follow ups are possible if the app is not
  installed in that server.

discord.js: `.setContexts(...)`, `.setIntegrationTypes(...)`. discord.py: `@app_commands.allowed_contexts(...)`,
`@app_commands.allowed_installs(...)`.

## Several languages

`name_localizations` and `description_localizations` take a map like `{ "de": "hilfe" }`.
`interaction.locale` is the language of the user, `interaction.guild_locale` that of the server.

## From prefix commands to slash commands

1. Make a list of the `!commands` with their arguments.
2. Turn arguments into typed options. `!mute @ben 10 spam` becomes `/timeout member: minutes: reason:`.
3. Keep the old command for a while with an answer like "Use /timeout now".
4. When nobody needs it any more, remove it together with the `MessageContent` intent.

discord.py has hybrid commands (`@commands.hybrid_command()`), one function for both forms. Good for step 3.

## What the raw answer looks like

`POST /interactions/{id}/{token}/callback` with one of these types:

| Type | Meaning |
|---|---|
| 4 | message |
| 5 | defer, shows "thinking..." |
| 6 | defer an update of the message with the button |
| 7 | update the message with the button |
| 8 | autocomplete choices |
| 9 | open a modal, not possible as the answer to a modal |

A defer can only set the private flag. A Components V2 flag has to come with the edit.
Later: `PATCH /webhooks/{app}/{token}/messages/@original` edits, `POST /webhooks/{app}/{token}` follows up.
These calls do not count against the global rate limit of the bot.
