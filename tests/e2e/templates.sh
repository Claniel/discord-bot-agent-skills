#!/usr/bin/env bash
# Start a template against the fake Discord: first as it is, then with the example commands of the
# other skills added the way their comments describe.
# usage: templates.sh js|py FOLDER_WITH_THE_TEMPLATE (dependencies installed)
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
lang=$1
cd "$2"
fake="python3 $root/skills/discord-bot-testing/scripts/fake_discord.py run"
components=$root/skills/discord-components/assets commands=$root/skills/discord-slash-commands/assets

if [ "$lang" = js ]; then
  deploy="npm run -s deploy" start="npm start"
else
  deploy="python3 bot.py deploy" start="python3 bot.py"
fi
$fake --before "$deploy" --scenario bot.scenario -- $start

python3 "$root/tests/e2e/add_command.py" . "$components/shop.$lang" "$commands/timeout.$lang"
$fake --before "$deploy" --scenario "$components/shop.scenario" -- $start
$fake --before "$deploy" --bot-permissions MODERATE_MEMBERS --scenario "$commands/timeout.scenario" -- $start
# without the permission the command has to say so instead of failing
$fake --before "$deploy" --do "/timeout member:Ben minutes:10" --do 'expect private "My role must be above theirs"' -- $start

# the export lines from the slash command skill, checked by its validator
if [ "$lang" = js ]; then
  line=$(grep '^node --input-type=module' "$root/skills/discord-slash-commands/SKILL.md")
else
  line=$(grep '^python3 -c "import asyncio' "$root/skills/discord-slash-commands/SKILL.md")
fi
bash -c "$line"
python3 "$root/skills/discord-slash-commands/scripts/check_payload.py" commands commands.json
rm commands.json

python3 "$root/skills/discord-bot-setup/scripts/check_bot_project.py" .
echo "template $lang passed"
