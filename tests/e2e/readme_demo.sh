#!/usr/bin/env bash
# The story of the README picture with real output: a bot that answers too late, the diagnosis, the fix.
# tools/make_demo.py draws docs/demo.svg from the files it writes.
# usage: NODE_PATH=folder/with/node_modules readme_demo.sh [FOLDER for the output files] (needs discord.js)
set -uo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
out=${1:-$(mktemp -d)}
mkdir -p "$out" && out=$(cd "$out" && pwd)
cd "$(mktemp -d)"
fake="python3 $root/skills/discord-bot-testing/scripts/fake_discord.py run"

cp "$root/tests/bots/weather/before.js" bot.js
$fake --log-file bot.log --log-lines 0 --do "/weather city:Oslo" -- node bot.js | tee "$out/before.txt"
grep -q "NO ANSWER within 3 s" "$out/before.txt" && grep -q "10062 Unknown interaction" "$out/before.txt" || exit 1

python3 "$root/skills/discord-error-doctor/scripts/error_doctor.py" bot.log | tee "$out/doctor.txt"
grep -q "Defer first" "$out/doctor.txt" && grep -q "your code: bot.js:15" "$out/doctor.txt" || exit 1

cp "$root/tests/bots/weather/after.js" bot.js
$fake --do "/weather city:Oslo" --do 'expect "light rain"' -- node bot.js | tee "$out/after.txt"
grep -q "^PASS" "$out/after.txt"
