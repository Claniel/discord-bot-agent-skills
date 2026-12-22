---
name: discord-voice
description: Make a Discord bot join voice channels and play audio with @discordjs/voice or discord.py, or fix one that stopped working. Covers the end to end encryption (DAVE) that Discord requires since March 2026, the library versions that support it, FFmpeg and Opus, the voice intent and permissions, UDP and hosting, voice close codes such as 4017, and a checker for the installed versions. Includes a tested /play command for both libraries. Use for music or sound bots, text to speech, "the bot joins but plays nothing", "the bot cannot join voice", or davey, sodium, opus and ffmpeg errors.
license: MIT
compatibility: The checker needs Python 3.9+. Voice needs Node.js 22.12+ with @discordjs/voice 0.19+, or discord.py 2.7+ with the voice extra, plus FFmpeg.
metadata:
  tested-with: Audio path and command logic with @discordjs/voice 0.19.2 and discord.py 2.7.1. The voice connection to Discord itself is not tested.
---

# Discord voice

## First: is the library new enough?

**Since March 1, 2026 Discord only accepts end to end encrypted voice connections (the DAVE protocol).** Bots
with older libraries cannot join any more, close code 4017. Code and tutorials from before then may look right and still fail.

| | Minimum | Install |
|---|---|---|
| discord.js | `@discordjs/voice` 0.19, Node.js 22.12 | `npm install @discordjs/voice@latest` |
| discord.py | 2.7, better 2.7.1 | `pip install -U "discord.py[voice]"` |

Both bring the DAVE package (`@snazzah/davey` or `davey`) with them. Then check everything:

```bash
python3 scripts/voice_check.py path/to/bot --encode
python3 scripts/voice_check.py path/to/bot --python path/to/bot/.venv/bin/python
```

It looks at the versions, the encryption, FFmpeg and Opus, and encodes one second of sound. It does not connect.

## A working /play command

[assets/play.js](assets/play.js) and [assets/play.py](assets/play.py) fit into the templates of
`discord-bot-setup`. They join the user's channel, play a local file and leave. The order matters:

1. Check that the user is in a voice channel, and answer privately if not.
2. **Defer.** Joining takes longer than 3 seconds sometimes.
3. Join and wait until the connection is ready, with a timeout and an answer when it fails.
4. Play, then disconnect when the player is idle.

Needed besides the code:

* Intents: `Guilds` and **`GuildVoiceStates`**. Without the second one the join never finishes. It is not privileged.
* Permissions in the channel: View Channel, Connect, Speak. In a full channel also Move Members.
* FFmpeg on the machine for everything that is not already Opus.

## Files

| Source | discord.js | discord.py | Load |
|---|---|---|---|
| Ogg with Opus | `createAudioResource(stream, { inputType: StreamType.OggOpus })` | `FFmpegOpusAudio(file, codec="copy")` | very low |
| mp3, wav, URL | `createAudioResource(file)` | `FFmpegOpusAudio(file)` | FFmpeg runs per stream |
| with volume control | `inlineVolume: true` | `PCMVolumeTransformer(FFmpegPCMAudio(file))` | highest, decodes and encodes |

Convert sounds that are played often once: `ffmpeg -i in.mp3 -c:a libopus -b:a 96k out.ogg`.

A bot may only play what the user has the right to play. Do not build downloads from music or video sites
whose terms forbid it. Local files, own streams and text to speech are fine.

## It does not work

| You see | Reason | Fix |
|---|---|---|
| close code 4017, or `davey library needed` | no DAVE support | update as above |
| never ready, then a timeout | UDP is blocked by the host, or the voice intent is missing | allow outgoing UDP, add the intent |
| joins, but is silent | the player has no subscriber, the file does not decode, or Speak is missing | `connection.subscribe(player)`, listen to the player's `error` event, check the permission. In stage channels the bot has to ask to speak |
| stops too early | FFmpeg ended with an error | read its error output, try the file with `ffmpeg -i file -f null -` |
| stutters | the event loop is blocked or the CPU is full | play Ogg Opus without encoding, move work out |
| `FFmpeg/avconv not found`, `ffmpeg was not found` | not on the PATH of the service or image | install it there, not only on your own computer |

More, also about versions, hosts and close codes: [references/troubleshooting.md](references/troubleshooting.md).

## What is tested, and what you must tell the user

The fake Discord of `discord-bot-testing` has no voice server. You can test everything up to the join (answers, missing file,
user not in a channel) and the audio path with `--encode`. **Whether sound arrives can only be heard in a real voice channel.** Say
that, and ask the user to try it.
