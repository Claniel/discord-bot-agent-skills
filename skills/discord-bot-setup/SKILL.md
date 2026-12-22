---
name: discord-bot-setup
description: Create a Discord bot from scratch or check an existing one, with discord.js 14 (Node.js) or discord.py 2 (Python). Ready templates with slash commands, a button, a form and autocomplete, safe token handling with .env, the right gateway intents and privileged intents (message content, server members, presence), the steps in the Developer Portal and a correct invite link. A project checker finds tokens in the code, a .env that git would commit, missing intents and code for old library versions. Use when someone wants to make a Discord bot, asks about intents, the bot token or the invite link, says the bot is online but gets no messages, or wants a bot project reviewed.
license: MIT
compatibility: Scripts need Python 3.9+ (standard library only). Templates need Node.js 22.12+ or Python 3.10+.
metadata:
  tested-with: discord.js 14.28, discord.py 2.7, started against the fake Discord of discord-bot-testing
---

# Discord bot setup

## 1. Choose the language

| | discord.js | discord.py |
|---|---|---|
| Take it when | the user knows JavaScript or TypeScript | the user knows Python, or needs Python libraries |
| Version | 14.28 or newer, not 13 | 2.7 or newer, not 1.x |
| Needs | Node.js 22.12+ (the library itself runs on 18) | Python 3.10+ for this template (the library itself runs on 3.8) |

If a project exists, keep its library. Do not mix `discord.py` with forks like
`py-cord` or `nextcord`: they use the same package name `discord` and break each other.

## 2. Copy the template

```bash
cp -r assets/discord-js my-bot && cd my-bot && npm install      # or
cp -r assets/discord-py my-bot && cd my-bot && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Copy the hidden files too (`.gitignore`, `.env.example`). Both templates do the same:

| Command | Shows |
|---|---|
| `/ping` | a reply with a button that still works after a restart |
| `/feedback` | a form (modal) with a select and a text field, private answer |
| `/docs` | autocomplete, then defer and edit |

One file per command: `src/commands/*.js` listed in `src/commands/index.js`, or
`cogs/*.py` listed in `EXTENSIONS` in `bot.py`. Remove the examples the user does not need.

## 3. Create the application (the user does this)

You cannot do this step. Give the user this list:

1. Open <https://discord.com/developers/applications>, **New Application**, choose a name.
2. **Bot** page: **Reset Token**, copy it into `.env` as `DISCORD_TOKEN=...`. It is shown once.
3. **Bot** page, *Privileged Gateway Intents*: turn on only what step 5 says.
4. **General Information**: copy the *Application ID* for the invite link.

**Never ask the user to paste the token into the chat, and never print it.** Whoever
has it controls the bot. If it was in a commit, a screenshot or a chat, it must be reset.

## 4. Invite link

```bash
python3 scripts/permissions.py invite 123456789012345678 SEND_MESSAGES EMBED_LINKS
```

Ask only for permissions the bot uses. Not `ADMINISTRATOR`: a leaked token would then
own every server. A bot that only answers slash commands needs no permissions at all:
interaction answers do not depend on Send Messages.

## 5. Intents

Intents say which events Discord sends. Start with `Guilds` only and add one when you
add a listener:

| The bot should | Intent | Privileged |
|---|---|---|
| answer slash commands, buttons, forms | `Guilds` | no |
| notice messages | `GuildMessages` | no |
| read what other people write | `MessageContent` | **yes** |
| welcome new members, list members | `GuildMembers` | **yes** |
| see who is online | `GuildPresences` | **yes** |
| see who is in voice, or join voice | `GuildVoiceStates` | no |
| react to reactions | `GuildMessageReactions` | no |

A privileged intent must be on in the code **and** in the Developer Portal, else the
gateway closes with 4014. Often it is not needed: slash commands instead of a prefix,
a message context menu command instead of reading all messages. The full event list and
the approval rules are in [references/intents.md](references/intents.md).

## 6. Register the commands and start

```bash
npm run deploy && npm start                   # discord.js
python3 bot.py deploy && python3 bot.py       # discord.py
```

With `GUILD_ID` in `.env` the commands appear in that server at once. Deploy again only
after a command was added or changed, not at every start.

## 7. Check the project

```bash
python3 scripts/check_bot_project.py path/to/bot
```

It reads files only and never prints a token. Fix every `PROBLEM`, then look at the notes.
Run it on an existing project before you change anything.

## 8. Test without a token

The user may not have a token yet, and you should not need it. With the
`discord-bot-testing` skill the bot runs against a local fake Discord:

```bash
python3 fake_discord.py run --before "npm run deploy" --scenario bot.scenario -- npm start
```

The templates bring a `bot.scenario` that passes. Add lines for each new command.

## Rules for the code you write

* Read the token from the environment, stop with a clear message when it is missing.
* Put state for buttons into the `custom_id` or a database, not into a variable: the
  bot will restart.
* Catch errors in one place and tell the user something short. In Node.js an error in an
  event handler that nobody catches ends the process.
* Close the client on SIGTERM, both templates do.
* Do not log message texts or tokens.
