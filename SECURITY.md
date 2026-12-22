# Security policy

## Reporting a problem

If you find a security issue in a script or in advice that a skill gives (for example a
way to make a script print a token, or an example command that lets users do more than
they should), please report it privately through
[GitHub private vulnerability reporting](https://github.com/Claniel/discord-bot-agent-skills/security/advisories/new).
Please do not open a public issue for it.

You should get an answer within a week.

## What the scripts do

* `fake_discord.py` listens on 127.0.0.1 only, starts the command you give it, and blocks connections of discord.js and
  discord.py bots to the real Discord while they run against it. The token variables are replaced by a text that is not a token.
* `check_bot_project.py` reads files and runs `git ls-files` and `git check-ignore`. It reports where a token is, never the token.
* `error_doctor.py` removes tokens from the lines it prints.
* `voice_check.py` starts `node`, `python` and `ffmpeg` to read their versions.
* No script sends data anywhere. Only `tools/refresh_data.py`, a tool for this repository, downloads the public Discord docs from GitHub.
