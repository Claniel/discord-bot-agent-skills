# How it works

`fake_discord.py` opens one port on 127.0.0.1 for the REST API and the gateway websocket, written with the
Python standard library. The bot starts as a child process with a few environment variables:

* `NODE_OPTIONS` loads `shim/fake-discord.cjs` before the bot. It changes the default address in
  `@discordjs/rest` and blocks name lookups for the domains of Discord.
* `PYTHONPATH` contains `shim/`, Python loads `sitecustomize.py` from there. It changes the addresses in
  `discord.http` and `discord.gateway` when the bot imports them, and blocks the same domains.

Nothing is written into the project. The bot files stay as they are.

## The test server

| | |
|---|---|
| Users | Ada (owner, role Admin), Ben (role Member), the bot |
| Roles from low to high | @everyone, Member, Test Bot, Admin |
| Channels | general, staff (hidden from the bot), Voice |

## What is checked like on Discord

* the first answer within 3 seconds (10062), only one first answer (40060), edits before an answer (10015),
* every message, modal and command list against the documented limits (50035), empty messages (50006),
* permissions with roles and channel overwrites (50001, 50013), role order for kick, ban, timeout, nickname and roles,
* intents: events only arrive with the right intent, message text only with Message Content, privileged
  intents that are off (4014), wrong token (401, 4004),
* private messages are only seen by the user who caused them.

The error code and message are the documented ones. The part after the colon in the transcript is an
explanation of the fake, Discord does not send it.

## In CI

```yaml
- uses: actions/setup-python@v7
  with: { python-version: "3.13" }
- run: git clone --depth 1 https://github.com/Claniel/discord-bot-agent-skills /tmp/skills
- run: python3 /tmp/skills/skills/discord-bot-testing/scripts/fake_discord.py run --before "npm run deploy" --scenario bot.scenario -- npm start
```

## In pytest or unittest

```python
import asyncio
import sys

sys.path.insert(0, "path/to/discord-bot-testing/scripts")
from fakediscord.runner import Runner
from fakediscord.server import FakeDiscord


async def scenario():
    server = await FakeDiscord().start()
    bot = Runner(server, [sys.executable, "bot.py"], before="python3 bot.py deploy")
    try:
        await bot.start()
        await bot.step("/ping")
        await bot.step('expect "Pong!"')          # raises StepError when it does not match
    finally:
        await bot.stop_bot()
        await server.stop()


def test_ping():
    asyncio.run(scenario())
```

`server.events` has everything the bot did, `server.messages` all messages by channel.

## A bot in Docker

The container needs the network of the host, the two shim variables and the shim folder at the same path:

```bash
SHIM=$PWD/scripts/fakediscord/shim
python3 scripts/fake_discord.py run --do "/ping" -- \
  docker run --rm --init --network host -v "$SHIM:$SHIM:ro" \
  -e DISCORD_TOKEN -e FAKE_DISCORD_API -e FAKE_DISCORD_GATEWAY -e NODE_OPTIONS -e PYTHONPATH my-bot
```

## Start the bot yourself

`python3 scripts/fake_discord.py serve --port 8787` runs only the server and prints the variables to
export in a second terminal, for example for a debugger. Every request is shown as one JSON line.

## Other libraries

A library works if its API and gateway addresses can be set. Point them at the values of `{api}` and
`{gateway}`, for example `--env API_URL={api}`. Only discord.js and discord.py are tested.
