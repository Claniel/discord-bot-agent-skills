# Steps and options

## Scenario files

One step per line, `#` starts a comment line, empty lines are ignored. Words are split like in a shell:
use quotes around spaces, `'` or `"`.

## User actions

* **`/name option:value ...`** sends a slash command. Values by type:
  * user: name or id (`Ada`, `Ben`, `@Zoe`)
  * channel: `general`, `staff`, `Voice`. The bot cannot see `staff`
  * role: `Member`, `Admin`, `Test Bot`
  * boolean: `true` or `false`, attachment: any file name, for example `cat.png`
  * choices: name or value, or the start of the name when only one fits

  Like in the real client you cannot leave out a required option, break a minimum or maximum, or use a command
  that is hidden from you. That gives a FAIL which says why.
* **`type /name option:text`** asks for autocomplete of the last option.
* **`click TEXT`** searches the newest message that shows this button to the user. Disabled buttons and links are refused.
* **`select MENU VALUE...`** takes labels or values. For user, role and channel selects the names from above.
* **`submit field=value ...`** answers the form that is open. A field that is left out keeps its default.
  Selects with several values: `pets=Cat,Dog`. Checkbox: `rules=yes`. File upload: `picture=a.png`.
* **`menu user "Command name" Ben`** and **`menu message "Command name"`**, the second takes the newest message.
* **`say "text"`** writes a message. `@bot` in the text mentions the bot.
* **`react 🎉`** reacts to the newest message. **`join Zoe`** adds a member.
* **`as NAME`**, **`in CHANNEL`** change who acts and where. **`wait 2`** waits seconds. **`restart`** restarts the bot.

## Expectations

`expect` looks at everything the bot did since the last user action and waits up to 2 seconds. Text is found
anywhere in content, embeds, Text Displays, labels, placeholders and file names, upper and lower case do not matter.

`expect action` finds: kicked, banned, unbanned, timed out, gave role, took role, set the nickname, reacted with,
started the thread, deleted messages.

## Options of `run`

| Option | Meaning |
|---|---|
| `--do STEP` | one step, can be repeated |
| `--scenario FILE` | steps from a file, before the `--do` steps |
| `--before COMMAND` | run once before the bot, must end with exit code 0 |
| `--cwd FOLDER` | folder to start the bot in |
| `--env NAME=VALUE` | extra variable. `{token}`, `{app_id}`, `{guild_id}`, `{api}`, `{gateway}` are filled in |
| `--bot-permissions A,B` | more permissions for the bot role. The bot starts with the usual ones, none for moderation |
| `--portal-intents A,B` | privileged intents that are on, `""` for none. Default: all |
| `--bad-token`, `--shards N` | refuse the token, recommend N shards |
| `--start-timeout S`, `--answer-timeout S` | wait longer for a slow start or slow work |
| `--show-log`, `--log-lines N`, `--log-file FILE` | the output of the bot |
| `--json` | transcript, errors and bot log as JSON |
