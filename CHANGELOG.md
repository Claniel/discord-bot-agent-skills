# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-22

First release, with eight skills checked against discord.js 14.28, discord.py 2.7,
`@discordjs/voice` 0.19 and the Discord API docs of December 2026.

### Added

- `discord-bot-setup`: templates for discord.js and discord.py, token handling, intents,
  invite links and a project checker.
- `discord-slash-commands`: options, autocomplete, registration, permissions, the 3 second
  rule, a tested `/timeout` command.
- `discord-components`: buttons, selects, modals and Components V2 with a payload validator
  and a tested shop example.
- `discord-bot-testing`: a local fake Discord that runs unchanged discord.js and discord.py
  bots without a token.
- `discord-error-doctor`: finds API, gateway, voice and library errors in a log and explains the fix.
- `discord-permissions`: permission numbers, role order, channel overwrites and invite links.
- `discord-voice`: DAVE encryption, versions, a `/play` command and a checker.
- `discord-bot-hosting`: Docker, compose, systemd, restarts and sharding.
- Limits, permissions, intents and error codes generated from the official docs, checked every week.
- Claude Code plugin marketplace, and install support for Codex, Cursor, Gemini CLI and other
  Agent Skills tools.

[1.0.0]: https://github.com/Claniel/discord-bot-agent-skills/releases/tag/v1.0.0
