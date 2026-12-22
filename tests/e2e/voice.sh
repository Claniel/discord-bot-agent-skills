#!/usr/bin/env bash
# Voice skill, as far as it can be tested without Discord: the checker, the audio path of the /play
# command, and the command itself in the template up to the voice connection.
# usage: voice.sh js|py FOLDER_WITH_THE_TEMPLATE (dependencies and FFmpeg installed)
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
lang=$1
cd "$2"
sounds=$PWD/sounds
mkdir -p "$sounds"
ffmpeg -hide_banner -loglevel error -y -f lavfi -i "sine=frequency=440:duration=2" -ar 48000 -ac 2 "$sounds/tone.mp3"
ffmpeg -hide_banner -loglevel error -y -i "$sounds/tone.mp3" -c:a libopus -b:a 96k "$sounds/tone.ogg"

python3 "$root/skills/discord-voice/scripts/voice_check.py" . --encode
python3 "$root/tests/e2e/add_command.py" . "$root/skills/discord-voice/assets/play.$lang"
if [ "$lang" = js ]; then
  cp "$root/tests/e2e/audio.mjs" .
  node audio.mjs "$PWD/src/commands/play.js" "$sounds"
  deploy="npm run -s deploy" start="node src/index.js"
else
  python3 "$root/tests/e2e/audio.py" cogs/play.py "$sounds"
  deploy="python3 bot.py deploy" start="python3 bot.py"
fi
python3 "$root/skills/discord-bot-testing/scripts/fake_discord.py" run --before "$deploy" \
  --do "/play file:tone.ogg" --do 'expect private "Join a voice channel first"' -- $start
echo "voice $lang passed"
