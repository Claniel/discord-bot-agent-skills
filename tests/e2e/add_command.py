#!/usr/bin/env python3
"""Add an example command to a template the way the comment at its top describes.

  add_command.py FOLDER skills/discord-components/assets/shop.js ...
"""
import os
import re
import shutil
import sys


def edit(path, pattern, replacement):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new, count = re.subn(pattern, replacement, text, count=1, flags=re.M)
    if not count:
        sys.exit(f"{path}: nothing matches {pattern}")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new)


folder = sys.argv[1]
for source in sys.argv[2:]:
    name, ending = os.path.splitext(os.path.basename(source))
    if ending == ".js":
        shutil.copy(source, os.path.join(folder, "src", "commands"))
        index = os.path.join(folder, "src", "commands", "index.js")
        edit(index, r"^import \* as ping.*$", rf"\g<0>\nimport * as {name} from './{name}.js';")
        edit(index, r"ping((?:, \w+)*)\]\.map", rf"ping\1, {name}].map")
        if name == "play":
            edit(os.path.join(folder, "src", "index.js"), r"\[GatewayIntentBits\.Guilds\]", "[GatewayIntentBits.Guilds, GatewayIntentBits.GuildVoiceStates]")
    else:
        shutil.copy(source, os.path.join(folder, "cogs"))
        edit(os.path.join(folder, "bot.py"), r'"\)  # add new cog', rf'", "cogs.{name}")  # add new cog')
        if name == "play":
            edit(os.path.join(folder, "bot.py"), r"^( *)intents\.guilds = True$", r"\g<0>\n\1intents.voice_states = True")
    print(f"added {name} to {folder}")
