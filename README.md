# Discord Bot Agent Skills for Claude Code, Codex, Cursor and Gemini CLI

**Eight tested Agent Skills that teach your AI coding agent to build, test and fix Discord bots with discord.js and discord.py, including a local fake Discord, so the agent can test your bot without a token.**

[![CI](https://github.com/Claniel/discord-bot-agent-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/Claniel/discord-bot-agent-skills/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Claniel/discord-bot-agent-skills)](https://github.com/Claniel/discord-bot-agent-skills/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![discord.js 14 and discord.py 2](https://img.shields.io/badge/discord.js%2014-discord.py%202-ffb454)

![A Discord bot answers too late, the agent sees it without a token, fixes it and tests again](docs/demo.svg)

*Real output. The bot is an ordinary discord.js bot, nothing in it was changed for the test.*

## Install

**Claude Code** (plugin marketplace):

```
/plugin marketplace add Claniel/discord-bot-agent-skills
/plugin install discord-bot@discord-bot-agent-skills
```

**Any agent** with the [skills CLI](https://github.com/vercel-labs/skills) (Codex, Cursor, Gemini CLI, Antigravity CLI, Claude Code and many more):

```bash
npx skills add Claniel/discord-bot-agent-skills
```

<details>
<summary><b>OpenAI Codex</b></summary>

```bash
npx skills add Claniel/discord-bot-agent-skills -a codex -g     # into ~/.agents/skills
```

Codex reads skills from `.agents/skills` in your project and `~/.agents/skills`.
Use a skill with `$discord-bot-testing` or pick it from `/skills`.
</details>

<details>
<summary><b>Gemini CLI and Antigravity CLI</b></summary>

```bash
gemini skills install https://github.com/Claniel/discord-bot-agent-skills.git --path skills
gemini skills list
```

Antigravity CLI: `npx skills add Claniel/discord-bot-agent-skills -a antigravity-cli`.
</details>

<details>
<summary><b>Cursor</b></summary>

```bash
npx skills add Claniel/discord-bot-agent-skills -a cursor          # project
npx skills add Claniel/discord-bot-agent-skills -a cursor -g       # all projects
```
</details>

<details>
<summary><b>By hand (any tool that reads SKILL.md folders)</b></summary>

```bash
git clone https://github.com/Claniel/discord-bot-agent-skills.git
cp -r discord-bot-agent-skills/skills/* ~/.agents/skills/      # or .claude/skills, .cursor/skills ...
```
</details>

## The skills

| Skill | What it does | Try asking |
|-------|--------------|------------|
| [discord-bot-testing](skills/discord-bot-testing/SKILL.md) | Runs your bot against a local fake Discord, sends slash commands, clicks, selects and forms, and shows the answers and errors. No token, no change to the bot | "Test my /shop command and all its buttons" |
| [discord-bot-setup](skills/discord-bot-setup/SKILL.md) | Templates for discord.js and discord.py, safe token handling, the right intents, invite link, a project checker | "Make me a Discord bot with a /ping command" |
| [discord-slash-commands](skills/discord-slash-commands/SKILL.md) | Options, choices, autocomplete, subcommands, registration, private answers, the 3 second rule | "Why does my slash command not show up?" |
| [discord-components](skills/discord-components/SKILL.md) | Buttons, select menus, modals and Components V2, with a validator that finds "Invalid Form Body" before Discord does | "Add a form with a dropdown to /report" |
| [discord-error-doctor](skills/discord-error-doctor/SKILL.md) | Reads a bot log, explains API errors, close codes and library exceptions, points to your line of code | "My bot says DiscordAPIError[10062], fix it" |
| [discord-permissions](skills/discord-permissions/SKILL.md) | Permission numbers both ways, role order, channel overwrites, invite links with the least permissions | "Why does my bot get Missing Permissions?" |
| [discord-voice](skills/discord-voice/SKILL.md) | Joining and playing audio with the encryption that Discord requires since March 2026, a version checker, a /play command | "My music bot cannot join voice any more" |
| [discord-bot-hosting](skills/discord-bot-hosting/SKILL.md) | Docker, Compose, systemd, clean stops, restart loops, sharding | "Keep my bot online on my VPS" |

Each skill works alone, so you can install only the ones you need.

## Test a Discord bot without a token

```bash
python3 skills/discord-bot-testing/scripts/fake_discord.py run \
  --before "npm run deploy" \
  --do "/ping" --do 'expect "Pong!"' --do "click Again" \
  -- npm start
```

The script starts a small Discord on your computer (REST API and gateway, Python standard library only), points the real
library at it and plays the user. It is strict where bots usually break: the 3 second rule, double answers, payload
limits, permissions and role order, privileged intents. Connections to the real Discord are blocked while it runs.
The step language and use in CI are described in [the skill](skills/discord-bot-testing/SKILL.md).

## What is tested

CI runs all of this on every change and once a week:

* **Both templates** with the real libraries: slash command, button, select menu, form, autocomplete, and a button that
  still works after a restart. On Linux, macOS and Windows.
* **Every example command** in the skills, added to the templates the way the skill describes.
* **Two larger bots**, one for each library, that must pass the same scenario with 31 user actions: every option type, every kind
  of select, Components V2, file uploads, context menus, reactions, threads, timeouts, roles and kicks.
* **Three public bot templates of other people, unchanged**:
  [kkrypt0nn/Python-Discord-Bot-Template](https://github.com/kkrypt0nn/Python-Discord-Bot-Template) (discord.py),
  [KevinNovak/Discord-Bot-TypeScript-Template](https://github.com/KevinNovak/Discord-Bot-TypeScript-Template) and
  [ZarScape/discord.js-v14-v2-template](https://github.com/ZarScape/discord.js-v14-v2-template) (Components V2).
* **34 broken bots** with classic mistakes. The fake Discord must report each one, and the error doctor must name the cause from
  the bot's own log.
* **The permission calculator** against `permissionsFor` of discord.js and `permissions_for` of discord.py on 2000 random servers.
* **The validator** on good and bad payloads, and on more than a thousand damaged ones.
* **Docker images, Compose file, systemd unit and sharding**, started against the fake Discord.
* **Limits, permission bits, intents and error codes** are generated from the
  [official Discord docs](https://github.com/discord/discord-api-docs) and compared with them every week.
* **The install commands** for Claude Code, the skills CLI and Gemini CLI.

**What is not tested:** nothing here ever connects to the real Discord, because that needs a token. The fake is a model of the documented
behavior. It has no voice server, no rate limits, and does not draw messages. For voice, the versions and the audio
encoding are tested, the voice connection is not. Try your bot once in a private test server before a release.

## FAQ

### How can I test a Discord bot without a token?

Run it against a fake Discord. `fake_discord.py run --do "/ping" -- node index.js` starts one, starts your bot and shows the answer.
It works with discord.js 14 and discord.py 2 and needs only Python 3.9.

### Why does Discord say "The application did not respond"?

The bot did not answer within 3 seconds. Defer first (`deferReply` or `response.defer()`), then do the slow work and edit the
reply. The other common reason is an exception before the answer, look at the bot log.

### Why does my bot get "Missing Permissions" although it has Administrator?

Because of the role order. A bot can only ban, kick, time out or give roles below its own highest role. Drag the bot's
role higher in Server Settings > Roles. `permissions.py can situation.json ban` shows it.

### Which intents does my bot need?

Only `Guilds` for slash commands, buttons and forms. Message Content, Server Members and Presence are privileged and must be
turned on in the Developer Portal. The project checker compares your intents with the events you use.

### Do the skills need my bot token?

No. No script asks for it, reads it or prints it.

### Does it work with TypeScript, py-cord or other libraries?

TypeScript bots with discord.js work, tested with plain Node.js and with tsx. Forks and other libraries are not tested.

## Related projects

- [Minecraft Server Agent Skills](https://github.com/Claniel/minecraft-server-agent-skills): the same idea for Minecraft server owners.

## Contributing

Corrections are welcome, most of all when the fake Discord differs from the real one. See [CONTRIBUTING.md](CONTRIBUTING.md).

If it saved you time, a star helps others find it.

## License

[MIT](LICENSE). The data files `limits.json`, `permissions.json`, `intents.json` and `errors.json` are generated from the
[Discord API docs](https://github.com/discord/discord-api-docs) and stay under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

Discord is a trademark of Discord Inc. This project is not affiliated with or endorsed by Discord.
