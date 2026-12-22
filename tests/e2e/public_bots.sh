#!/usr/bin/env bash
# Public bot templates of other people, unchanged, at a fixed commit. This shows whether the fake Discord
# works with code that was not written for it.
# usage: public_bots.sh py|v2|ts WORK_FOLDER (installs their dependencies, so run it in CI or in a container)
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
work=$2
fake="python3 $root/skills/discord-bot-testing/scripts/fake_discord.py run"

get() {   # repository commit
  git init -q "$work/bot" && cd "$work/bot"
  git fetch -q --depth 1 "https://github.com/$1.git" "$2" && git checkout -q FETCH_HEAD
}

case $1 in
py)   # discord.py: hybrid commands, prefix commands, a database, commands registered by a chat message
  get kkrypt0nn/Python-Discord-Bot-Template 043fa1d64bd4595170ad86044ab2ee80369bc4df
  python3 -m pip install -q -r requirements.txt
  $fake --env PREFIX=! --bot-permissions KICK_MEMBERS,BAN_MEMBERS,MANAGE_NICKNAMES,MANAGE_MESSAGES --scenario "$root/tests/e2e/public_py.scenario" -- python3 bot.py
  ;;
v2)   # discord.js: Components V2 with files and galleries
  get ZarScape/discord.js-v14-v2-template 8c035cbaad309f6a53d26b8a3fe9bdffbf931f43
  npm ci --no-audit --no-fund --silent
  $fake --scenario "$root/tests/e2e/public_v2.scenario" -- npm start
  ;;
ts)   # discord.js in TypeScript: its own build, commands registered one by one, small caches
  get KevinNovak/Discord-Bot-TypeScript-Template 7b331a160b0c8573872d911569380286b553ba10
  npm ci --no-audit --no-fund --silent
  for name in config debug bot-sites; do cp "config/$name.example.json" "config/$name.json"; done
  sed -i 's/<YOUR_DISCORD_ID>/900000000000000201/; s/<DISCORD_BOT_ID>/900000000000000001/' config/config.json
  $fake --before "npm run commands:register" --scenario "$root/tests/e2e/public_ts.scenario" -- npm start
  ;;
esac
