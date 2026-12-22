#!/usr/bin/env bash
# The story of the README picture with real output: a bot that answers too late, the diagnosis, the fix.
# usage: readme_demo.sh [FOLDER for the output files] (needs discord.js)
set -uo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
out=${1:-$(mktemp -d)}
fake="python3 $root/skills/discord-bot-testing/scripts/fake_discord.py run --cwd $root/tests/bots/weather"

$fake --log-file "$out/bot.log" --log-lines 0 --do "/weather city:Oslo" -- node before.js | tee "$out/before.txt"
grep -q "NO ANSWER within 3 s" "$out/before.txt" && grep -q "10062 Unknown interaction" "$out/before.txt" || exit 1
python3 "$root/skills/discord-error-doctor/scripts/error_doctor.py" "$out/bot.log" | tee "$out/doctor.txt"
grep -q "Defer first" "$out/doctor.txt" || exit 1
$fake --do "/weather city:Oslo" --do 'expect "light rain"' -- node after.js | tee "$out/after.txt"
grep -q "PASS" "$out/after.txt"
