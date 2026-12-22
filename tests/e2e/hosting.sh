#!/usr/bin/env bash
# Hosting skill: build both images, start the bot in the container against the fake Discord and stop it with
# SIGTERM, check the compose file and the systemd unit, and run both bots with two shards.
# usage: hosting.sh WORK_FOLDER (needs Docker, discord.py, and Node.js with npm)
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
work=$1
assets=$root/skills/discord-bot-hosting/assets
shim=$root/skills/discord-bot-testing/scripts/fakediscord/shim
fake="python3 $root/skills/discord-bot-testing/scripts/fake_discord.py run"
cp -r "$root/skills/discord-bot-setup/assets/." "$work"

for kind in node python; do
  folder=$work/discord-$([ $kind = node ] && echo js || echo py)
  image=discord-bot-skills-$kind
  cp "$assets/Dockerfile.$kind" "$folder/Dockerfile"
  cp "$assets/dockerignore" "$folder/.dockerignore"
  cp "$assets/compose.yaml" "$folder/compose.yaml"
  echo "DISCORD_TOKEN=must-not-be-in-the-image" > "$folder/.env"
  (cd "$folder" && docker compose config --quiet && docker build -q -t "$image" .)
  if docker run --rm --entrypoint sh "$image" -c 'test -e .env || [ "$(id -u)" = 0 ]'; then
    echo "$image contains .env or runs as root"; exit 1
  fi
  container="docker run --rm --init --network host --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges
    -v $shim:$shim:ro -e DISCORD_TOKEN -e GUILD_ID -e FAKE_DISCORD_API -e FAKE_DISCORD_GATEWAY -e NODE_OPTIONS -e PYTHONPATH $image"
  deploy=$([ $kind = node ] && echo "node src/deploy-commands.js" || echo "python bot.py deploy")
  out=$($fake --before "$(echo $container) $deploy" --do "/ping" --do 'expect "Pong!"' --do "restart" --do "click Again" --do 'expect "number 2"' -- $container)
  echo "$out"
  if grep -q "did not stop within" <<< "$out"; then echo "$image ignores SIGTERM"; exit 1; fi
done

unit=$work/discord-bot.service
sed 's#/usr/bin/node#/bin/true#; s#^User=.*#User=nobody#' "$assets/discord-bot.service" > "$unit"
if command -v systemd-analyze > /dev/null; then systemd-analyze verify "$unit" && echo "systemd unit is valid"; fi

cd "$work/discord-js"
npm install --no-audit --no-fund --silent
cp "$assets/shard.js" src/
$fake --shards 2 --before "npm run -s deploy" --do "/ping" --do 'expect "Pong!"' -- node src/shard.js
cd "$work/discord-py"
sed 's/class Bot(commands.Bot)/class Bot(commands.AutoShardedBot)/' bot.py > sharded.py
$fake --shards 2 --before "python3 sharded.py deploy" --do "/ping" --do 'expect "Pong!"' -- python3 sharded.py
echo "hosting passed"
