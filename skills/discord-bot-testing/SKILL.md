---
name: discord-bot-testing
description: Test a Discord bot without a token and without touching a real server. Starts a small local fake Discord (REST API and gateway) and runs the user's unchanged discord.js 14 or discord.py 2 bot against it, sends slash commands, autocomplete, button clicks, select choices, form submits, messages, reactions and member joins, and shows what the bot answered. Reports the errors Discord would give, such as Unknown interaction after 3 seconds, Missing Permissions, Invalid Form Body and disallowed intents. Use after writing or changing any bot code, when the user has no token yet, to reproduce a bug, or to add automatic bot tests to CI.
license: MIT
compatibility: Python 3.9+ (standard library only). The bot needs its own runtime and packages (Node.js 18+ with discord.js 14, or Python 3.8+ with discord.py 2). Linux, macOS, Windows.
metadata:
  tested-with: discord.js 14.28, discord.py 2.7
---

# Test a Discord bot without a token

`scripts/fake_discord.py` starts a fake Discord on this computer, starts the bot against it, plays the
user and prints the conversation. **Use it after every change to a bot**, like you would run unit tests.

```bash
python3 scripts/fake_discord.py run \
  --before "npm run deploy" \
  --do "/ping" --do 'expect "Pong!"' --do "click Again" --do 'expect "Pong number 2"' \
  -- npm start
```

```text
commands  docs feedback ping (server)
online    discord.js 14.28.1 after 0.9 s, intents: GUILDS
Ada       /ping
bot       answers after 7 ms: "Pong!" [Again]
ok        Pong!
Ada       click Again
bot       updates the message after 9 ms: "Pong number 2!" [Again]
ok        Pong number 2
PASS      2 steps, 2 checks, 0 API errors
```

* The bot needs **no change** and no token. The runner sets the environment variables `DISCORD_TOKEN`,
  `BOT_TOKEN`, `TOKEN`, `CLIENT_ID`, `GUILD_ID` and similar names. Another name: `--env MY_TOKEN={token}`.
* Everything after `--` is the command that starts the bot. `--before` runs once first in the same
  environment, for example the command deploy script.
* Connections to the real Discord are blocked, so a real token in `.env` is never sent out.
* Exit code 0 means PASS, 1 FAIL. An API error or a missing answer is a FAIL unless a step expects it.

## Steps

| Step | Meaning |
|---|---|
| `/timeout member:Ben minutes:10` | slash command, options as `name:value`, quotes around spaces |
| `/config log set channel:general` | subcommand |
| `type /docs page:perm` | autocomplete while typing the last option |
| `click Again` | button, by label or `custom_id` |
| `select "Choose something" Cake` | select menu, by placeholder or `custom_id`, then the values |
| `submit topic=Idea message="More cats"` | send the open form, fields by `custom_id` or label |
| `menu user "Who is this" Ben`, `menu message "Report"` | context menu command |
| `say "hello"`, `react 👍`, `join Zoe` | message, reaction, new member |
| `as Ben` | go on as another user. Ada owns the server, Ben is a normal member |
| `restart` | stop and start the bot, to see if old buttons still work |
| `expect "text"` | the last step led to a message with this text |
| `expect private "text"`, `expect public "text"` | only visible to the user, or not |
| `expect form "Title"`, `expect choices "text"`, `expect action "timed out Ben"` | other results |
| `expect error 50013`, `expect no-answer` | the failure is wanted here |
| `expect not "text"` | must not happen |

Longer tests go into a file with one step per line: `--scenario bot.scenario`. Without `--do` and
`--scenario` the steps are read from standard input. All steps and options:
[references/steps.md](references/steps.md).

## How to work with it

1. Read the bot's start command and command names from `package.json`, the README or the code.
2. Run it with one simple step. If the bot does not come online, the bot log is printed below. Give the
   log to the `discord-error-doctor` skill if the reason is not clear.
3. Write one scenario line per feature you changed, with an `expect` behind it. Include one wrong input
   and one user without the permission (`as Ben`).
4. Keep the scenario file in the project and tell the user how to run it.

## Try what goes wrong

| Question | Option |
|---|---|
| What if a privileged intent is off in the Developer Portal? | `--portal-intents ""` gives 4014 |
| What if the token is wrong? | `--bad-token` |
| What if the bot role lacks a permission? | that is the default for moderation permissions. Give them with `--bot-permissions BAN_MEMBERS,MANAGE_MESSAGES` |
| What with sharding? | `--shards 2` |

## Read the output

| Line | Meaning |
|---|---|
| `NO ANSWER within 3 s` | the user would see "The application did not respond", for a button "This interaction failed". Defer first, or look for an exception in the bot log |
| `ERROR 10062 Unknown interaction` | answered too late |
| `ERROR 40060 ... already been acknowledged` | answered twice |
| `ERROR 50035 Invalid Form Body: data.embeds[0].title: ...` | the named field breaks a limit |
| `ERROR 50013 Missing Permissions: needs BAN_MEMBERS` | the bot role lacks it, or the role order is wrong |
| `note ... privileged intent` | must be switched on in the Developer Portal too |
| `the fake Discord does not support: GET /...` | a gap of the fake, not a bug of the bot |

## What it cannot tell you

It is a model of the documented behavior, not Discord. Not simulated: voice, rate limits, how a message
looks, link embeds, threads in forums, webhooks of others, monetization, linked roles, OAuth2 login. A bot that uses
raw HTTP to a hard coded address or another library (py-cord, Eris, JDA) needs the `serve` mode or does not
work. Before a release, try the bot once in a private test server. Say that to the user, do not claim that
the bot was tested on Discord.

Docker, CI, pytest and `serve` mode: [references/how-it-works.md](references/how-it-works.md).
