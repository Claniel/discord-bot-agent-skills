# Contributing

Thanks for helping people build better Discord bots with their AI agents. Fixes, new
facts and new skills are welcome.

## The one rule: verify it

Every limit, version, error message and library name in a skill must be checked, not
remembered. Good sources, in order:

1. A run of a real discord.js or discord.py bot against the fake Discord, or a real log
   (paste the lines in your pull request, without tokens, names and ids).
2. The official docs in [discord/discord-api-docs](https://github.com/discord/discord-api-docs).
3. The source or docs of [discord.js](https://discord.js.org) and [discord.py](https://discordpy.readthedocs.io).

If something changed between versions, say which version it applies to.

## Layout

```
skills/<skill-name>/SKILL.md         instructions the agent reads first (under 250 lines)
skills/<skill-name>/references/      longer docs the agent opens when needed
skills/<skill-name>/scripts/         Python 3.9+, standard library only
skills/<skill-name>/assets/          templates and examples, all of them run in CI
shared/                              scripts and data that several skills use
tools/refresh_data.py                makes the data files from the official docs
tools/sync_shared.py                 copies shared/ into the skills
tests/unit/                          unit tests, no packages needed
tests/e2e/                           tests with the real libraries
tests/bots/                          the bots for these tests
```

Edit `check_payload.py`, `permissions.py` and the JSON files only in `shared/`, then run
`python3 tools/sync_shared.py`. Limits, permission bits, intents and error codes are never typed by hand:
`python3 tools/refresh_data.py` reads them from the official docs and stops with a clear message when a
sentence there has changed.

## Before you open a pull request

```bash
python3 tools/lint_skills.py
python3 tools/sync_shared.py --check
python3 -m unittest discover -s tests/unit
```

With discord.py or discord.js installed you can also run what CI runs:

```bash
python3 tests/e2e/broken_bots.py py
bash tests/e2e/templates.sh py path/to/a/copy/of/the/template
```

When the fake Discord behaves differently from the real one, please open an issue with the request, the real answer
and a link to the docs. These reports are the most useful ones.

## Writing style

* Plain English, short sentences, concrete commands.
* No em dashes or en dashes (the linter checks this).
* Scripts never print a token, and never send anything to a server that the user did not name.
