#!/usr/bin/env python3
"""Look through a discord.js or discord.py project for the usual setup mistakes.

  check_bot_project.py path/to/bot
  check_bot_project.py . --json

Finds: a token in the code, .env that git would commit, intents that are missing
for the events in use, privileged intents nobody needs, code for old library
versions, commands that are registered at every start, blocking calls and invite
links with Administrator. Reads files only, starts nothing and sends nothing.
A token is never printed. Exit code 0: clean or only notes, 1: problems, 2: wrong usage.

The intents come from intents.json, generated from the official docs.
Python 3.9 or newer, standard library only.
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "intents.json"), encoding="utf-8") as _fh:
    INTENTS = {i["name"]: i for i in json.load(_fh)["intents"]}
SKIP = {"node_modules", ".git", ".venv", "venv", "env", "__pycache__", "dist", "build", ".tox", "site-packages", ".next", "coverage"}
CODE = {".js": "js", ".mjs": "js", ".cjs": "js", ".ts": "js", ".mts": "js", ".py": "py"}
TEXT = set(CODE) | {".json", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".md", ".txt", ".sh", ".env", ""}
TOKEN = re.compile(r"(?<![\w-])[MNO][\w-]{23,27}\.[\w-]{6}\.[\w-]{27,}(?![\w-])")
PRIVILEGED = [n for n, i in INTENTS.items() if i.get("privileged")]

# discord.py events, and which intents make them arrive. The rest of the mapping is in intents.json.
PY_EVENTS = {
    "message": "GUILD_MESSAGES", "message_edit": "GUILD_MESSAGES", "message_delete": "GUILD_MESSAGES", "raw_message_delete": "GUILD_MESSAGES",
    "raw_message_edit": "GUILD_MESSAGES", "bulk_message_delete": "GUILD_MESSAGES", "member_join": "GUILD_MEMBERS",
    "member_remove": "GUILD_MEMBERS", "raw_member_remove": "GUILD_MEMBERS", "member_update": "GUILD_MEMBERS", "user_update": "GUILD_MEMBERS",
    "presence_update": "GUILD_PRESENCES", "voice_state_update": "GUILD_VOICE_STATES", "reaction_add": "GUILD_MESSAGE_REACTIONS",
    "reaction_remove": "GUILD_MESSAGE_REACTIONS", "raw_reaction_add": "GUILD_MESSAGE_REACTIONS", "raw_reaction_remove": "GUILD_MESSAGE_REACTIONS",
    "member_ban": "GUILD_MODERATION", "member_unban": "GUILD_MODERATION", "audit_log_entry_create": "GUILD_MODERATION",
    "guild_channel_create": "GUILDS", "guild_channel_delete": "GUILDS", "guild_role_create": "GUILDS", "guild_join": "GUILDS",
    "guild_remove": "GUILDS", "thread_create": "GUILDS", "invite_create": "GUILD_INVITES", "invite_delete": "GUILD_INVITES",
    "scheduled_event_create": "GUILD_SCHEDULED_EVENTS", "typing": "GUILD_MESSAGE_TYPING",
}
# discord.py attribute of discord.Intents, where the name differs from the documented one.
PY_NAMES = {
    "GUILD_MEMBERS": ["members"], "GUILD_PRESENCES": ["presences"], "GUILD_MODERATION": ["moderation", "bans"],
    "GUILD_EXPRESSIONS": ["expressions", "emojis_and_stickers", "emojis"], "GUILD_INTEGRATIONS": ["integrations"], "GUILD_WEBHOOKS": ["webhooks"],
    "GUILD_INVITES": ["invites"], "GUILD_VOICE_STATES": ["voice_states"], "GUILD_MESSAGES": ["guild_messages", "messages"],
    "GUILD_MESSAGE_REACTIONS": ["guild_reactions", "reactions"], "GUILD_MESSAGE_TYPING": ["guild_typing", "typing"], "DIRECT_MESSAGES": ["dm_messages", "messages"],
    "DIRECT_MESSAGE_REACTIONS": ["dm_reactions", "reactions"], "DIRECT_MESSAGE_TYPING": ["dm_typing", "typing"], "MESSAGE_CONTENT": ["message_content"],
    "GUILD_SCHEDULED_EVENTS": ["guild_scheduled_events"], "AUTO_MODERATION_CONFIGURATION": ["auto_moderation_configuration", "auto_moderation"],
    "AUTO_MODERATION_EXECUTION": ["auto_moderation_execution", "auto_moderation"], "GUILD_MESSAGE_POLLS": ["guild_polls", "polls"],
    "DIRECT_MESSAGE_POLLS": ["dm_polls", "polls"], "GUILDS": ["guilds"],
}
OLD_JS = {
    r"\bnew MessageEmbed\b": "MessageEmbed is EmbedBuilder since discord.js 14",
    r"\bIntents\.FLAGS\b": "Intents.FLAGS is GatewayIntentBits since discord.js 14",
    r"\bnew Message(?:Button|ActionRow|SelectMenu)\b": "the Message... builders are ButtonBuilder, ActionRowBuilder and StringSelectMenuBuilder since discord.js 14",
    r"\bephemeral:\s*true\b": "'ephemeral: true' is deprecated, use 'flags: MessageFlags.Ephemeral'",
    r"\bfetchReply:\s*true\b": "'fetchReply: true' is deprecated, use 'withResponse: true'",
    r"\.(?:once|on)\(\s*['\"]ready['\"]": "the 'ready' event is called 'clientReady' now, use Events.ClientReady",
}


def snake(name):
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).upper()


def camel(name):
    return "".join(w.capitalize() for w in name.split("_"))


class Report:
    def __init__(self, root):
        self.root, self.items = root, []

    def add(self, level, where, text, fix=""):
        path, _, line = where.rpartition(":") if re.search(r":\d+$", where) else (where, "", "")
        shown = os.path.relpath(path, self.root) if path else ""
        self.items.append({"level": level, "where": f"{shown}:{line}" if line else shown, "text": text, "fix": fix})


def walk(root):
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in sorted(files):
            path = os.path.join(folder, name)
            if (os.path.splitext(name)[1] in TEXT or name.startswith(".env")) and os.path.getsize(path) < 1_000_000:
                yield path


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def strip_comments(text, lang):
    """Blank out comments, so that a hint in a comment does not count as code. Keeps line numbers."""
    pattern = r"(?m)(?<![:'\"])//.*$|/\*[\s\S]*?\*/" if lang == "js" else r"(?m)(?<!['\"])#(?![0-9a-fA-F]{6}).*$"
    return re.sub(pattern, lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def git(root, *args):
    try:
        done = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done


def check_secrets(root, files, report):
    for path, text in files.items():
        name = os.path.basename(path)
        if name.startswith(".env") and name != ".env.example":
            tracked = git(root, "ls-files", "--error-unmatch", path)
            ignored = git(root, "check-ignore", "-q", path)
            if tracked and tracked.returncode == 0:
                report.add("problem", path, "git tracks this file, the token in it is in the history",
                           "Reset the token in the Developer Portal, then: git rm --cached " + name + ", and add it to .gitignore")
            elif ignored and ignored.returncode == 1:
                report.add("problem", path, "nothing stops git from committing this file", f"Add {name} to .gitignore")
            continue
        for m in TOKEN.finditer(text):
            report.add("problem", f"{path}:{line_of(text, m.start())}", "this looks like a bot token in a normal file",
                       "Reset it in the Developer Portal (it must count as public), then read it from an environment variable")


def check_versions(root, files, report):
    lang = set()
    for path, text in files.items():
        name = os.path.basename(path)
        if name == "package.json":
            try:
                deps = json.loads(text).get("dependencies") or {}
            except ValueError:
                report.add("problem", path, "package.json is not valid JSON")
                continue
            if "discord.js" in deps:
                lang.add("js")
                major = re.search(r"(\d+)", deps["discord.js"])
                if major and int(major.group(1)) < 14:
                    report.add("problem", path, f"discord.js {deps['discord.js']} is too old", "npm install discord.js@latest, then follow the v14 guide on discordjs.guide")
            voice = re.search(r"(\d+)\.(\d+)", deps.get("@discordjs/voice", ""))
            if voice and (int(voice.group(1)), int(voice.group(2))) < (0, 19):
                report.add("problem", path, "@discordjs/voice before 0.19 cannot join voice channels any more, Discord requires end to end encryption",
                           "npm install @discordjs/voice@latest, needs Node.js 22.12 or newer")
        elif re.fullmatch(r"requirements.*\.txt|pyproject\.toml", name):
            for m in re.finditer(r"(?im)^\W*(discord(?:\.py)?|py-cord|nextcord|disnake)(\[\w+\])?\s*(?:[=~<>!]=?\s*([\d.]+))?", text):
                package, version = m.group(1).lower(), m.group(3)
                where = f"{path}:{line_of(text, m.start(1))}"
                if package == "discord":
                    report.add("note", where, "'discord' is only a mirror of discord.py", "Write discord.py")
                if package in ("discord", "discord.py"):
                    lang.add("py")
                    if version and tuple(map(int, version.split(".")[:1])) < (2,):
                        report.add("problem", where, f"discord.py {version} is too old, slash commands need 2.0", "Use discord.py>=2.7")
                else:
                    report.add("note", where, f"this project uses {package}, not discord.py. The advice of these skills fits only partly")
        elif name == "discord.py":
            report.add("problem", path, "a file with this name hides the discord library", "Rename it, for example to bot.py, and delete __pycache__")
    for path, text in files.items():
        kind = CODE.get(os.path.splitext(path)[1])
        if kind and re.search(r"['\"]discord\.js['\"]|^\s*(?:import|from) discord\b", text, re.M):
            lang.add(kind)
    return lang


def check_intents(code, report):
    """Compare the events in use with the intents in use, for each language."""
    for lang in ("js", "py"):
        sources = {p: t for p, t in code.items() if CODE[os.path.splitext(p)[1]] == lang}
        joined = "\n".join(sources.values())
        if lang == "js":
            asked = {snake(n) for t in sources.values() if "GatewayIntentBits" in t or "IntentsBitField" in t for n in re.findall(r"\.(\w+)", t)} & set(INTENTS)
            place = re.compile(r"\bintents\s*:")
        else:
            asked = {n for n, attrs in PY_NAMES.items() if any(re.search(rf"intents\.{a}\s*=\s*True|Intents\([^)]*\b{a}\s*=\s*(?!False)", joined, re.I) for a in attrs)}
            if re.search(r"Intents\.default\(\)", joined):
                asked |= {n for n in INTENTS if n not in PRIVILEGED}
            if re.search(r"Intents\.all\(\)", joined):
                asked |= set(INTENTS)
            place = re.compile(r"\bintents\s*=")
        spot = next((f"{p}:{line_of(t, place.search(t).start())}" for p, t in sources.items() if place.search(t)), None)
        if not spot:
            continue
        needed = {}
        events = {e: n for n, i in INTENTS.items() if n != "MESSAGE_CONTENT" and not n.startswith("DIRECT") for e in i["events"]}
        for path, text in sources.items():
            if lang == "js":
                for m in re.finditer(r"\.(?:on|once)\(\s*(?:Events\.(\w+)|['\"](\w+)['\"])", text):
                    name = m.group(1) or m.group(2)
                    intent = events.get(snake(name[0].upper() + name[1:]))
                    if intent:
                        needed.setdefault(intent, (name, f"{path}:{line_of(text, m.start())}"))
            else:
                for m in re.finditer(r"async def on_(\w+)\(", text):
                    if m.group(1) in PY_EVENTS:
                        needed.setdefault(PY_EVENTS[m.group(1)], ("on_" + m.group(1), f"{path}:{line_of(text, m.start())}"))
            handler = re.search(r"(?:MessageCreate|messageCreate['\"])\s*,\s*(?:async\s*)?\(?\s*(\w+)|async def on_message\(\s*(?:self\s*,\s*)?(\w+)", text)
            reads = handler and re.search(rf"\b{handler.group(1) or handler.group(2)}\.content\b", text)
            prefix = lang == "py" and re.search(r"@(?:\w+\.)?command\(", text) and re.search(r"command_prefix\s*=\s*(?!commands\.when_mentioned\b)", joined)
            if reads or prefix:
                pos = reads.start() if reads else prefix.start()
                needed.setdefault("MESSAGE_CONTENT", ("the text of messages", f"{path}:{line_of(text, pos)}"))
        write = (lambda n: f"GatewayIntentBits.{camel(n)}") if lang == "js" else (lambda n: f"intents.{PY_NAMES.get(n, [n.lower()])[0]} = True")
        for intent, (what, where) in needed.items():
            if intent not in asked:
                extra = ", and turn it on in the Developer Portal (Bot page)" if intent in PRIVILEGED else ""
                report.add("problem", where, f"{what} needs the {intent} intent, without it nothing arrives", f"Add {write(intent)}{extra}")
        for intent in sorted(asked & set(PRIVILEGED)):
            if intent in needed:
                report.add("note", spot, f"{intent} is privileged, it must be on in the Developer Portal (Bot page)")
            else:
                report.add("note", spot, f"{intent} is privileged and nothing here seems to need it", "Remove it if you can, apps with 10,000 users need an approval for it")
        if "GUILDS" not in asked:
            report.add("problem", spot, "the GUILDS intent is missing, the bot will know no servers, channels or roles", f"Add {write('GUILDS')}")


def check_code(code, report):
    for path, text in code.items():
        js = CODE[os.path.splitext(path)[1]] == "js"

        def each(pattern, level, message, fix="", flags=0):
            for m in re.finditer(pattern, text, flags):
                report.add(level, f"{path}:{line_of(text, m.start())}", message, fix)
        if js:
            for pattern, message in OLD_JS.items():
                each(pattern, "note" if "deprecated" in message or "called" in message else "problem", message)
            for m in re.finditer(r"(?:ClientReady|clientReady|['\"]ready['\"])", text):
                block = text[m.end():m.end() + 1500]
                if re.search(r"commands\.set\(|applicationCommands\(|applicationGuildCommands\(", block):
                    report.add("note", f"{path}:{line_of(text, m.start())}", "commands are registered at every start", "Move it to a separate deploy script, there is a limit of 200 new commands per day")
                    break
        else:
            if re.search(r"^\s*(?:import|from) discord\b", text, re.M):
                each(r"\btime\.sleep\(", "problem", "time.sleep stops the whole bot", "await asyncio.sleep(...)")
                each(r"\brequests\.(?:get|post|put|patch|delete|request)\(", "problem", "requests blocks the whole bot, interactions fail after 3 seconds", "Use aiohttp")
            each(r"async def on_ready\([^)]*\)[^\n]*\n(?:[ \t]+[^\n]*\n|\n)*?[ \t]+[^\n]*tree\.sync\(", "note", "commands are synced in on_ready, it can run many times",
                 "Sync in a separate command or once in setup_hook")
        each(r"oauth2/authorize\?[^\s'\"`]*permissions=8(?!\d)", "note", "the invite link asks for Administrator", "Ask only for what the bot uses: permissions.py invite")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.folder)
    if not os.path.isdir(root):
        print(f"error: {args.folder} is not a folder", file=sys.stderr)
        return 2
    files = {}
    for path in walk(root):
        with open(path, encoding="utf-8", errors="replace") as fh:
            files[path] = fh.read()
    report = Report(root)
    langs = check_versions(root, files, report)
    if not langs:
        print("error: found no discord.js or discord.py in this folder", file=sys.stderr)
        return 2
    code = {p: strip_comments(t, CODE[os.path.splitext(p)[1]]) for p, t in files.items() if os.path.splitext(p)[1] in CODE}
    check_secrets(root, files, report)
    check_intents(code, report)
    check_code(code, report)
    items = sorted(report.items, key=lambda i: i["level"] != "problem")
    problems = sum(i["level"] == "problem" for i in items)
    if args.json:
        print(json.dumps({"libraries": sorted({"js": "discord.js", "py": "discord.py"}[x] for x in langs), "items": items}, indent=2))
    else:
        for i in items:
            print(f"{i['level'].upper():8}{i['where']}: {i['text']}")
            if i["fix"]:
                print(f"        fix: {i['fix']}")
        print(f"{problems} problem{'s' if problems != 1 else ''}, {len(items) - problems} note{'s' if len(items) - problems != 1 else ''}, {len(code)} code files read")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
