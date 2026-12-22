#!/usr/bin/env python3
"""Check that this computer and this project are ready for Discord voice.

  voice_check.py path/to/bot              checks what the project uses (discord.js or discord.py)
  voice_check.py path/to/bot --encode     also encode one second of sound with FFmpeg to Opus
  voice_check.py . --python .venv/bin/python

Since March 2026 Discord only accepts voice connections with end to end
encryption (DAVE). Old library versions cannot join any more. This looks at the
installed versions of the voice library, DAVE, the encryption package, FFmpeg
and Opus. It does not connect to Discord. Exit code 0: ready, 1: not ready,
2: wrong usage. Python 3.9 or newer, standard library only.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

NODE_MIN, VOICE_MIN, PY_MIN = (22, 12), (0, 19), (2, 7)
ASK_PYTHON = """
import json
from importlib import metadata
out = {}
for name in ("discord.py", "davey", "PyNaCl"):
    try:
        out[name] = metadata.version(name)
    except metadata.PackageNotFoundError:
        out[name] = None
try:
    import discord
    discord.opus.is_loaded() or discord.opus._load_default()
    out["opus"] = discord.opus.is_loaded()
except Exception as exc:
    out["opus"] = False
print(json.dumps(out))
"""
ASK_NODE = """
const { createRequire } = require('node:module');
const { join } = require('node:path');
const fs = require('node:fs');
const crypto = require('node:crypto');
const need = createRequire(join(process.cwd(), 'x.js'));
const version = (name, from = need) => {
  for (const base of from.resolve.paths(name) ?? []) {
    try { return JSON.parse(fs.readFileSync(join(base, name, 'package.json'), 'utf8')).version; } catch {}
  }
  return null;
};
const out = { node: process.versions.node, aes: crypto.getCiphers().includes('aes-256-gcm') };
const names = ['discord.js', '@discordjs/voice', '@snazzah/davey', 'sodium-native', 'sodium', 'libsodium-wrappers', '@noble/ciphers', '@stablelib/xchacha20poly1305', '@discordjs/opus', 'opusscript', 'ffmpeg-static'];
for (const name of names) out[name] = version(name);
if (!out['@snazzah/davey'] && out['@discordjs/voice']) {
  try { out['@snazzah/davey'] = version('@snazzah/davey', createRequire(need.resolve('@discordjs/voice'))); } catch {}
}
console.log(JSON.stringify(out));
"""


def numbers(version):
    return tuple(int(n) for n in re.findall(r"\d+", version or "")[:3])


def run(command, cwd=None):
    try:
        done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done if done.returncode == 0 else None


def libraries(folder):
    found = set()
    try:
        with open(os.path.join(folder, "package.json"), encoding="utf-8") as fh:
            if "discord.js" in json.load(fh).get("dependencies", {}):
                found.add("discord.js")
    except (OSError, ValueError, AttributeError):
        pass
    for name in ("requirements.txt", "pyproject.toml"):
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                if re.search(r"\bdiscord(\.py)?\b", fh.read()):
                    found.add("discord.py")
        except OSError:
            pass
    return found


def check_js(folder, add):
    done = run(["node", "-e", ASK_NODE], folder)
    if not done:
        add(False, "Node.js", "not found", "Install Node.js 22.12 or newer")
        return
    v = json.loads(done.stdout)
    add(numbers(v["node"]) >= NODE_MIN, "Node.js", v["node"], "@discordjs/voice needs Node.js 22.12 or newer")
    add(bool(v["@discordjs/voice"]) and numbers(v["@discordjs/voice"]) >= VOICE_MIN, "@discordjs/voice", v["@discordjs/voice"], "npm install @discordjs/voice@latest")
    add(bool(v["@snazzah/davey"]), "DAVE (@snazzah/davey)", v["@snazzah/davey"], "npm install @snazzah/davey")
    ciphers = [n for n in ("sodium-native", "sodium", "libsodium-wrappers", "@noble/ciphers", "@stablelib/xchacha20poly1305") if v[n]]
    add(v["aes"] or bool(ciphers), "encryption", ", ".join((["aes-256-gcm from Node.js"] if v["aes"] else []) + ciphers), "npm install libsodium-wrappers")
    encoder = next((n for n in ("@discordjs/opus", "opusscript") if v[n]), None)
    add(True if encoder else None, "Opus encoder", encoder, "npm install @discordjs/opus. Not needed if you only play Ogg or WebM files with Opus inside")
    return v["ffmpeg-static"]


def check_py(python, add):
    done = run([python, "-c", ASK_PYTHON])
    if not done:
        add(False, "Python", None, f"{python} does not run")
        return
    v = json.loads(done.stdout)
    add(bool(v["discord.py"]) and numbers(v["discord.py"]) >= PY_MIN, "discord.py", v["discord.py"], 'pip install -U "discord.py[voice]"')
    add(bool(v["davey"]), "DAVE (davey)", v["davey"], 'pip install "discord.py[voice]"')
    add(bool(v["PyNaCl"]), "PyNaCl", v["PyNaCl"], 'pip install "discord.py[voice]"')
    add(v["opus"], "Opus library", "loaded" if v["opus"] else None, "Install libopus: apt install libopus0, or brew install opus")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--python", default=sys.executable, help="the Python that runs the bot, for example .venv/bin/python")
    ap.add_argument("--encode", action="store_true", help="encode one second of sound with FFmpeg")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not os.path.isdir(args.folder):
        print(f"error: {args.folder} is not a folder", file=sys.stderr)
        return 2
    libs = libraries(args.folder)
    if not libs:
        print("error: no package.json or requirements.txt with discord.js or discord.py in this folder", file=sys.stderr)
        return 2
    rows = []

    def add(ok, name, value, fix):
        rows.append({"ok": ok, "name": name, "value": value or "missing", "fix": "" if ok else fix})
    static = check_js(args.folder, add) if "discord.js" in libs else None
    if "discord.py" in libs:
        check_py(args.python, add)
    ffmpeg = shutil.which("ffmpeg")
    done = run([ffmpeg, "-version"]) if ffmpeg else None
    version = re.search(r"version (\S+)", done.stdout).group(1) if done else None
    add(bool(version or static), "FFmpeg", version or (static and f"ffmpeg-static {static}"), "Install ffmpeg: apt install ffmpeg, brew install ffmpeg or winget install ffmpeg")
    if version:
        encoders = run([ffmpeg, "-hide_banner", "-encoders"])
        add("libopus" in (encoders.stdout if encoders else ""), "FFmpeg with libopus", "yes", "This FFmpeg was built without libopus, install the full build")
        if args.encode:
            done = run([ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-ar", "48000", "-ac", "2",
                        "-c:a", "libopus", "-f", "null", "-"])
            add(bool(done), "encode one second", "works" if done else None, "FFmpeg could not encode Opus, run it by hand to see why")
    ready = not any(r["ok"] is False for r in rows)
    if args.json:
        print(json.dumps({"ready": ready, "libraries": sorted(libs), "checks": rows}, indent=2))
    else:
        for r in rows:
            print(f"{ {True: 'ok', False: 'MISSING', None: 'note'}[r['ok']]:9}{r['name']}: {r['value']}")
            if r["fix"]:
                print(f"         fix: {r['fix']}")
        print("Ready for voice. Not checked: the connection itself, it needs outgoing UDP." if ready else "Not ready for voice.")
    return 0 if ready else 1


if __name__ == "__main__":
    sys.exit(main())
