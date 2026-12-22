# Voice troubleshooting

## Versions

| Package | Version that matters |
|---|---|
| `@discordjs/voice` | 0.19.0 added DAVE, 0.19.1 always installs `@snazzah/davey`, 0.19.2 is current (December 2026) |
| Node.js | 22.12 or newer for 0.19 |
| encryption for `@discordjs/voice` | AES-256-GCM of Node.js is enough on normal computers. `tweetnacl` is not supported since 0.18, use `libsodium-wrappers` or `@noble/ciphers` if you need a package |
| `discord.py` | 2.7.0 added DAVE, 2.7.1 stops with a clear error when `davey` is missing |
| `PyNaCl` | 1.5, comes with `discord.py[voice]` |

`generateDependencyReport()` from `@discordjs/voice` prints what the library found.

## Close codes of the voice connection

They look like gateway close codes but mean other things. `error_doctor.py --voice-code N` knows all.

| Code | Meaning | What to do |
|---|---|---|
| 4006, 4009 | session no longer valid, timeout | join again |
| 4014 | disconnected: channel deleted, bot moved or kicked out | do not reconnect, unless it was only moved |
| 4015 | voice server crashed | the library resumes |
| 4016 | unknown encryption mode | update the library |
| 4017 | DAVE required | update the library |
| 4022 | call ended | do not reconnect |

## Hosting

* Voice needs **outgoing UDP** to changing ports. Many free hosts and some company networks block it. Nothing has
  to be opened for incoming connections.
* Containers: the default bridge network of Docker works. Install FFmpeg in the image:
  `RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*`.
* Serverless platforms do not work, the connection has to stay open.
* discord.py on Linux also needs `libopus0`. Alpine images need extra work for `davey` and `PyNaCl`, prefer the `slim` images.

## Long running music

* Reconnect after a move: discord.js, on `Disconnected` wait up to 5 seconds for `Signalling` or `Connecting`, destroy the connection if
  neither comes. discord.py does it by itself.
* Leave when everybody else has left (`voiceStateUpdate`, `on_voice_state_update`), it saves bandwidth.
* One player per server. Keep them in a map with the server id as the key.

## Listening

Receiving audio is not documented by Discord as a stable feature. `@discordjs/voice` has a receiver, discord.py has none. Record people only
with their clear consent, many countries require it.
