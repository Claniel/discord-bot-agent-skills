---
name: discord-bot-hosting
description: Keep a Discord bot online with Docker, Docker Compose or systemd, restart it safely, read its logs, update it without double answers and split it into shards. Tested Dockerfiles for discord.js and discord.py, a compose file, a systemd unit and a sharding start file. Use when someone wants a bot to run 24/7 on a server or VPS, when it goes offline after closing the terminal, restarts in a loop, answers twice, does not stop cleanly, gets rate limited on a shared host, or comes near 2,500 servers.
license: MIT
compatibility: Docker with Compose, or Linux with systemd.
metadata:
  tested-with: Images built and started against the fake Discord of discord-bot-testing, unit checked with systemd-analyze
---

# Host a Discord bot

A bot is one process that keeps a connection open. It needs no open port, no domain and no web server, about
100 to 300 MB of memory, and a host that lets it run all the time. Serverless platforms and web hosting with sleep do not fit.

**Exactly one copy may run with one token.** Two copies answer every command twice, and one of them gets
40060 or 10062. Stop the copy on your computer before you start it on the server.

## Docker

```bash
cp assets/Dockerfile.node my-bot/Dockerfile        # or assets/Dockerfile.python
cp assets/dockerignore my-bot/.dockerignore
cp assets/compose.yaml my-bot/
cd my-bot && docker compose up -d --build
docker compose logs -f
```

* `.env` stays outside the image (`.dockerignore`), compose passes it as environment variables.
* The bot runs as a normal user, with a read only file system. If it writes files, add a volume.
* The start command is `node src/index.js`, not `npm start`: npm does not pass on the stop signal.
* Update: `git pull && docker compose up -d --build`. The old container stops before the new one starts.

## systemd

[assets/discord-bot.service](assets/discord-bot.service) has the setup commands at the top. After changes:

```bash
systemd-analyze verify /etc/systemd/system/discord-bot.service
sudo systemctl restart discord-bot && journalctl -u discord-bot -n 50 -f
```

Use the full path of Node.js or of the Python in the virtual environment. Versions installed with `nvm` live in a
home folder that a service cannot see.

## Restarting

* `restart: unless-stopped` or `Restart=on-failure` are right. **An endless restart loop is dangerous:** each start is
  a login, and after 1000 logins in 24 hours Discord ends all sessions and resets the token. The unit file stops after 5 failed starts.
* A wrong token (4004) or a missing privileged intent (4014) does not get better by restarting. Read the log first.
* Do not register commands at every start, that uses up a daily limit too.
* Stop cleanly: on SIGTERM close the client. Both templates do, else the bot stays "online" for a while.

## Problems

| You see | Look at |
|---|---|
| offline after closing the terminal | it ran in the SSH session, use one of the ways above |
| works at home, not on the server | `node --version` or `python3 --version` there, missing `.env`, missing FFmpeg |
| answers twice | a second copy runs: `docker ps`, `systemctl list-units`, `ps aux`, another host. Reset the token if you cannot find it |
| `error code: 1015`, 429 before the login | the shared address of the host is blocked, ask for another one |
| killed without an error | out of memory: `docker inspect -f '{{.State.OOMKilled}}' NAME`, `journalctl -k` |
| `.env` has no effect | quotes or spaces in the file, wrong folder, container not created again after the change |

## Sharding

One connection holds up to 2,500 servers, then login fails with 4011. Plan for it from about 1,000 servers, not before.

* discord.js: start [assets/shard.js](assets/shard.js) instead of `index.js`. Each shard is its own process and sees only its own
  servers, use `client.shard.fetchClientValues(...)` for totals.
* discord.py: change `commands.Bot` to `commands.AutoShardedBot`, everything stays in one process.

What changes in your code, more machines and memory tips: [references/growing.md](references/growing.md).

## Before it goes live

1. The `discord-bot-testing` scenario passes, also with the production start command.
2. `check_bot_project.py` of `discord-bot-setup` has no problems.
3. The user knows how to read the log, how to update and how to stop the bot.
4. Data (SQLite, JSON files) is on a volume and gets a backup.
