---
name: discord-error-doctor
description: Explain and fix Discord bot errors from a log or an error code. Knows the API error codes (50001 Missing Access, 50013 Missing Permissions, 10062 Unknown interaction, 40060 already acknowledged, 50035 Invalid Form Body), the gateway close codes (4004, 4013, 4014 disallowed intents), rate limits (429), voice close codes and the exceptions of discord.js and discord.py, and points to the line in the user's own code. Use when a bot crashes, does not start, does not answer, prints a DiscordAPIError, HTTPException, Forbidden, NotFound, LoginFailure, TokenInvalid or PrivilegedIntentsRequired, or when someone pastes a Discord error.
license: MIT
compatibility: Python 3.9+ (standard library only).
metadata:
  tested-with: Logs of real broken bots with discord.js 14.28 and discord.py 2.7, recorded against the fake Discord of discord-bot-testing
---

# Discord error doctor

## 1. Run it on the log

```bash
python3 scripts/error_doctor.py bot.log
node src/index.js 2>&1 | python3 scripts/error_doctor.py -
docker logs my-bot 2>&1 | python3 scripts/error_doctor.py -
python3 scripts/error_doctor.py --code 50013          # one code, API, HTTP or gateway
python3 scripts/error_doctor.py --voice-code 4014     # voice close codes have other meanings
```

For each problem it prints the log line, the line in the user's code, why it happens and what to do. For
Invalid Form Body it lists the wrong fields. Tokens in the log are not printed. `--json` for more work with it.

Ask for the whole log, not only the last line. The first error is usually the cause.

## 2. The usual ones

| Error | Real reason most of the time | Fix |
|---|---|---|
| `10062 Unknown interaction` | first answer after more than 3 seconds, or two copies of the bot run | defer first, stop the old copy |
| `40060 Interaction has already been acknowledged` | two handlers or two copies answer | one answer, then `followUp` or `editReply` |
| `50013 Missing Permissions` | role order, or a channel overwrite | check with the `discord-permissions` skill |
| `50001 Missing Access` | the bot cannot see the channel, or was invited without `applications.commands` | View Channel, or invite again |
| `50035 Invalid Form Body` | a limit is broken, the fields are named below the error | validator of `discord-components` |
| `4014`, `Used disallowed intents`, `PrivilegedIntentsRequired` | a privileged intent is off in the Developer Portal | turn it on, or remove it from the code |
| `4004`, `TokenInvalid`, `LoginFailure`, `401` | wrong, empty or reset token | new token in `.env`, check that `.env` is loaded |
| `50006 Cannot send an empty message` | an empty variable, often message text without the Message Content intent | log the value, check the intent |
| `50007 Cannot send messages to this user` | direct messages are closed | catch it and go on |
| `429` again and again | loops over members or channels, commands registered at every start | do less, let the library wait |

## 3. No error in the log

| The user sees | Look at |
|---|---|
| "The application did not respond" | an exception that is swallowed, or a slow call before the first answer |
| "This interaction failed" on an old button | the collector or view is gone, see `discord-components` |
| the bot is online but ignores messages | GuildMessages and Message Content intents |
| the command is missing | registration, see `discord-slash-commands` |
| the bot is offline without a message | the host stopped it, see `discord-bot-hosting` |

discord.js: an error in an async handler that nobody catches ends the process. discord.py: errors in commands
are only logged, and only when logging is set up (`discord.utils.setup_logging()` or `client.run`).

## 4. Prove the fix

Reproduce the error first, then fix it, then run the same steps again. With the `discord-bot-testing` skill
that works without a token:

```bash
python3 fake_discord.py run --do "/ban user:Ben" -- npm start
```

Tell the user the cause in one sentence, the change you made, and what they have to do themselves, for example
in the Developer Portal or in the server settings.

How errors look in both libraries, and how to handle them in code:
[references/handling-errors.md](references/handling-errors.md).
