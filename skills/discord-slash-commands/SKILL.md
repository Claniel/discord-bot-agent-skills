---
name: discord-slash-commands
description: Write and register Discord slash commands and context menu commands with discord.js or discord.py. Covers options, choices, autocomplete, subcommands, guild or global registration, default permissions, private (ephemeral) answers and the 3 second rule with defer, edit and follow up. A checker compares command JSON with the documented limits before you send it. Use when a slash command does not show up, shows up twice, "The application did not respond" or "Unknown interaction" appears, when a command needs options or autocomplete, or when prefix commands should become slash commands.
license: MIT
compatibility: Scripts need Python 3.9+ (standard library only).
metadata:
  tested-with: discord.js 14.28, discord.py 2.7, started against the fake Discord of discord-bot-testing
---

# Slash commands

## The rule behind most bugs

**The first answer has to arrive within 3 seconds.** After it, the bot has 15 minutes to
edit or follow up. Exactly one first answer per interaction.

| You want to | discord.js | discord.py |
|---|---|---|
| answer now | `interaction.reply(...)` | `interaction.response.send_message(...)` |
| work first, answer later | `await interaction.deferReply()` then `interaction.editReply(...)` | `await interaction.response.defer(thinking=True)` then `interaction.edit_original_response(...)` |
| send one more message | `interaction.followUp(...)` | `interaction.followup.send(...)` |
| answer privately | `flags: MessageFlags.Ephemeral` | `ephemeral=True` |
| open a form | `interaction.showModal(...)`, only as the first answer | `interaction.response.send_modal(...)`, only as the first answer |

* Defer before any database call, HTTP request or AI model, not after it.
* Private or public is decided by the first answer. A private defer cannot become public.
* Autocomplete cannot be deferred. Answer from memory or a cache.
* Do not write `ephemeral: true` or `fetchReply: true` in discord.js, both are deprecated.
  Use `flags` and `withResponse`.

## Write a command

The complete example `/timeout` has typed options, choices, limits, default permissions
and the checks a moderation command needs: [assets/timeout.js](assets/timeout.js) and
[assets/timeout.py](assets/timeout.py). Both run in CI, copy from there.

Option types: string, integer, number, boolean, user, channel, role, mentionable,
attachment. Prefer a typed option to parsing text: Discord checks it before the bot sees it.

* Required options come first.
* `choices` for up to 25 fixed values, autocomplete for more or changing values. Not both.
* Autocomplete is only a suggestion. Users can send any text, check it again in the command.
* Numbers: `min_value` and `max_value`. Strings: `min_length` and `max_length`.

## Register the commands

| | One server (guild) | Everywhere (global) |
|---|---|---|
| For | development, private bots | release |
| Visible | at once | shortly after, clients may need a reload (Ctrl+R) |

* Register all commands with **one PUT** (`rest.put(...)`, `tree.sync()`). It replaces the
  whole list, so old commands disappear.
* Register in a separate step (`npm run deploy`, `python3 bot.py deploy`), not at every start.
  Only 200 new commands per day and server are allowed.
* Same command twice in the list? It is registered globally and in the server. Send an empty
  list to one of them: `rest.put(Routes.applicationGuildCommands(app, guild), { body: [] })`, or
  `tree.clear_commands(guild=guild)` followed by `await tree.sync(guild=guild)`.

## A command does not show up

Go through this list in order:

1. Did the deploy step run without an error, and in the same server? Guild commands exist only there.
2. Was the bot invited with the scope `applications.commands`? The `bot` scope brings it along
   in new links, very old invites may lack it. Inviting again is safe.
3. Does the user have the permission from `default_member_permissions`? Admins of the server can also
   hide commands in Server Settings > Integrations.
4. Does the channel allow *Use Application Commands* for the user?
5. Reload the client with Ctrl+R.
6. discord.py: was the cog loaded before `tree.sync()`, and are the commands copied to the server with
   `tree.copy_global_to(guild=...)` when you sync to one server?

## Permissions

`default_member_permissions` hides the command from members without these permissions.
`"0"` means admins only. It is a default: server admins can change it, so a dangerous command
should check again in the code.

It checks the **user**. What the **bot** may do is decided by its own role. For bans, kicks,
timeouts and roles check both, see `/timeout` in the assets and the `discord-permissions` skill.

## Check before sending

```bash
python3 scripts/check_payload.py commands commands.json
```

Prints every broken limit with its path, for example `[2].options[0].name`. To get the JSON:

```bash
node --input-type=module -e "import { commands } from './src/commands/index.js'; console.log(JSON.stringify([...commands.values()].map((c) => c.data.toJSON())))" > commands.json
python3 -c "import asyncio, json, bot; b = bot.Bot(); asyncio.run(b.setup_hook()); print(json.dumps([c.to_dict(b.tree) for c in b.tree.get_commands()]))" > commands.json
```

(Written for the templates of `discord-bot-setup`, change the import for other projects.)

## Test it

With the `discord-bot-testing` skill, no token needed:

```bash
python3 fake_discord.py run --before "npm run deploy" --do '/timeout member:Ben minutes:"1 hour"' -- npm start
```

More: subcommands, context menus, localization, installing to users and moving from prefix
commands are in [references/command-reference.md](references/command-reference.md).
