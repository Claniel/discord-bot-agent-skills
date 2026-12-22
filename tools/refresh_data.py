#!/usr/bin/env python3
"""Build the JSON data files in shared/ from the official Discord docs.

The docs are public: https://github.com/discord/discord-api-docs
Permission bits, intents, error codes and limits are read from the tables and
sentences there, so nothing in the skills depends on somebody's memory. If
Discord rewords a sentence that holds a limit, this tool stops and names it.

  python3 tools/refresh_data.py                 newest docs, rewrite the files
  python3 tools/refresh_data.py --docs DIR      read a local clone instead
  python3 tools/refresh_data.py --check         compare with the newest docs, change nothing
  python3 tools/refresh_data.py --check --pinned   compare with the commit the files came from

Run tools/sync_shared.py afterwards: it copies the files into the skills.
Standard library only, and git to find the newest version.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.path.join(ROOT, "shared")
REPO = "discord/discord-api-docs"
FILES = {
    "permissions": "developers/topics/permissions.mdx",
    "codes": "developers/topics/opcodes-and-status-codes.mdx",
    "gateway": "developers/events/gateway.mdx",
    "message": "developers/resources/message.mdx",
    "poll": "developers/resources/poll.mdx",
    "components": "developers/components/reference.mdx",
    "commands": "developers/interactions/application-commands.mdx",
    "interactions": "developers/interactions/receiving-and-responding.mdx",
    "rates": "developers/topics/rate-limits.mdx",
    "reference": "developers/reference.mdx",
}


class DocsChanged(Exception):
    """A table or a sentence is not where this tool expects it."""


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "discord-bot-agent-skills refresh_data"})
    with urllib.request.urlopen(req, timeout=60) as res:
        return res.read().decode("utf-8")


def newest_commit():
    # git and not the GitHub API, which answers 403 on shared addresses such as CI runners
    done = subprocess.run(["git", "ls-remote", f"https://github.com/{REPO}.git", "refs/heads/main"], capture_output=True, text=True, timeout=60)
    if not done.stdout:
        raise OSError(f"git ls-remote found no main branch in {REPO}: {done.stderr.strip()}")
    return done.stdout.split()[0]


def load_docs(folder=None, commit=None):
    docs = {}
    for key, path in FILES.items():
        if folder:
            with open(os.path.join(folder, path), encoding="utf-8") as fh:
                docs[key] = fh.read()
        else:
            docs[key] = fetch(f"https://raw.githubusercontent.com/{REPO}/{commit}/{path}")
    return docs


def plain(cell):
    """Table cell to plain text: links become their label, code marks and escapes go away."""
    cell = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cell)
    return cell.replace("`", "").replace("\\*", "").replace("**", "").strip()


def section(text, heading):
    """Text between a heading line and the next heading line."""
    m = re.search(r"^#{1,6} +" + re.escape(heading) + r"\s*$", text, re.M)
    if not m:
        raise DocsChanged(f"heading '{heading}' not found")
    rest = text[m.end():]
    end = re.search(r"^#{1,6} ", rest, re.M)
    return rest[: end.start()] if end else rest


def table(text, heading):
    """First Markdown table under a heading, as a list of rows of plain cells."""
    rows = []
    for line in section(text, heading).splitlines():
        if line.startswith("|"):
            rows.append([plain(c) for c in line.strip().strip("|").split("|")])
        elif rows:
            break
    if len(rows) < 3:
        raise DocsChanged(f"no table under '{heading}'")
    return rows[2:]


def row(text, heading, field):
    for cells in table(text, heading):
        if cells[0].rstrip("?* ").strip() == field:
            return " | ".join(cells[1:])
    raise DocsChanged(f"field '{field}' not found under '{heading}'")


def number(raw):
    return int(raw.replace(",", ""))


def permissions(docs):
    out = []
    for cells in table(docs["permissions"], "Bitwise Permission Flags"):
        m = re.match(r"([A-Z_]+)", cells[0])
        bit = re.search(r"1 << (\d+)", cells[1])
        value = re.search(r"0x([0-9A-Fa-f]+)", cells[1])
        if not (m and bit and value) or int(value.group(1), 16) != 1 << int(bit.group(1)):
            raise DocsChanged(f"permission row {cells[:2]}")
        out.append({"name": m.group(1), "bit": int(bit.group(1)), "channels": cells[3].replace(" ", "")})
    # The star that marks "the owner needs two-factor authentication" is lost in plain(), so read it from the source.
    starred = set(re.findall(r"^\| ([A-Z_]+) \\\* ", docs["permissions"], re.M))
    for p in out:
        if p["name"] in starred:
            p["needs_2fa"] = True
    if len(out) < 45 or not starred:
        raise DocsChanged("permission table is much shorter than expected")
    return {"permissions": out}


def intents(docs):
    block = section(docs["gateway"], "List of Intents")
    out, current = [], None
    for line in block.splitlines():
        m = re.match(r"([A-Z_]+) \(1 << (\d+)\)\s*(\**)", line)
        if m:
            current = {"name": m.group(1), "bit": int(m.group(2)), "events": []}
            out.append(current)
            continue
        m = re.match(r"\s+- ([A-Z_]+)", line)
        if m and current:
            current["events"].append(m.group(1))
    privileged = set(re.findall(r"^- \[?`([A-Z_]+)`", section(docs["gateway"], "Privileged Intents"), re.M))
    if len(out) < 18 or len(privileged) != 3:
        raise DocsChanged(f"intents: {len(out)} found, privileged: {sorted(privileged)}")
    for i in out:
        if i["name"] in privileged:
            i["privileged"] = True
    return {"intents": out}


def errors(docs):
    text = docs["codes"]
    out = {
        "json": {c[0]: c[1] for c in table(text, "JSON Error Codes")},
        "http": {c[0].split(" ")[0]: c[1] for c in table(text, "HTTP Response Codes")},
        "gateway_close": {c[0]: {"name": c[1], "reconnect": c[3] == "true"}
                          for c in table(text, "Gateway Close Event Codes")},
        "voice_close": {c[0]: {"name": c[1]} for c in table(text, "Voice Close Event Codes")},
    }
    if len(out["json"]) < 200 or "10062" not in out["json"] or "4014" not in out["gateway_close"]:
        raise DocsChanged("error code tables are much shorter than expected")
    return out


# name: (file, heading, field or None, regex with the number in group 1)
# With a field the regex runs on that table row, without it on the whole section.
LIMITS = {
    "message.content": ("message", "JSON/Form Params", "content", r"up to ([\d,]+) characters"),
    "message.embeds": ("message", "JSON/Form Params", "embeds", r"Up to (\d+)"),
    "message.embed_total": ("message", "JSON/Form Params", "embeds", r"up to ([\d,]+) characters"),
    "message.stickers": ("message", "JSON/Form Params", "sticker_ids", r"up to (\d+)"),
    "message.nonce": ("message", "JSON/Form Params", "nonce", r"up to (\d+)"),
    "message.request_mib": ("message", "Limitations", None, r"maximum request size when sending a message is \*\*(\d+) MiB"),
    "message.attachments": ("codes", "JSON Error Codes", "30015", r"\((\d+)\)"),
    "message.file_mib": ("reference", "Uploading Files", None, r"default limit is `(\d+) MiB`"),
    "message.mention_roles": ("message", None, None, r"Array of role ids to mention, max (\d+)"),
    "message.mention_users": ("message", None, None, r"Array of user ids to mention, max (\d+)"),
    "message.legacy_rows": ("components", "Legacy Message Component Behavior", None, r"up to (\d+) action rows"),
    "message.v2_components": ("components", None, None, r"Messages allow up to (\d+) total components"),
    "message.v2_text": ("components", "Text Display", None, r"total up to\s+(\d+) characters"),
    "message.attachment_description": ("message", "Attachment Structure", "description", r"max (\d+)"),
    "embed.title": ("message", "Embed Limits", "title", r"([\d,]+)"),
    "embed.description": ("message", "Embed Limits", "description", r"([\d,]+)"),
    "embed.fields": ("message", "Embed Limits", "fields", r"([\d,]+)"),
    "embed.field_name": ("message", "Embed Limits", "field.name", r"([\d,]+)"),
    "embed.field_value": ("message", "Embed Limits", "field.value", r"([\d,]+)"),
    "embed.footer": ("message", "Embed Limits", "footer.text", r"([\d,]+)"),
    "embed.author": ("message", "Embed Limits", "author.name", r"([\d,]+)"),
    "component.custom_id": ("components", "Custom ID", "custom_id", r"1-(\d+) characters"),
    "row.buttons": ("components", "Action Row Structure", "components", r"Up to (\d+)"),
    "button.label": ("components", "Button Structure", "label", r"max (\d+)"),
    "button.url": ("components", "Button Structure", "url", r"max (\d+)"),
    "select.options": ("components", "String Select Structure", "options", r"max (\d+)"),
    "select.placeholder": ("components", "String Select Structure", "placeholder", r"max (\d+)"),
    "select.values": ("components", "String Select Structure", "max_values", r"max (\d+)"),
    "option.label": ("components", "Select Option Structure", "label", r"max (\d+)"),
    "option.value": ("components", "Select Option Structure", "value", r"max (\d+)"),
    "option.description": ("components", "Select Option Structure", "description", r"max (\d+)"),
    "text_input.length": ("components", "Text Input Structure", "max_length", r"max (\d+)"),
    "text_input.value": ("components", "Text Input Structure", "value", r"max (\d+)"),
    "text_input.placeholder": ("components", "Text Input Structure", "placeholder", r"max (\d+)"),
    "gallery.items": ("components", "Media Gallery Structure", "items", r"1 to (\d+)"),
    "media.description": ("components", "Media Gallery Item Structure", "description", r"max (\d+)"),
    "collapsible.items": ("components", "Collapsible Structure", "items", r"1 to (\d+)"),
    "collapsible.label": ("components", "Collapsible Item Structure", "label", r"1-(\d+)"),
    "collapsible.description": ("components", "Collapsible Item Structure", "description", r"1-(\d+)"),
    "label.label": ("components", "Label Structure", "label", r"max (\d+)"),
    "label.description": ("components", "Label Structure", "description", r"max (\d+)"),
    "file_upload.values": ("components", "File Upload Structure", "max_values", r"max (\d+)"),
    "file_upload.types": ("components", "File Upload Structure", "file_types", r"max (\d+)"),
    "radio.min_options": ("components", "Radio Group Structure", "options", r"min (\d+)"),
    "radio.options": ("components", "Radio Group Structure", "options", r"max (\d+)"),
    "checkbox_group.options": ("components", "Checkbox Group Structure", "options", r"max (\d+)"),
    "overflow.groups": ("components", "Overflow Menu Structure", "groups", r"1 to (\d+)"),
    "overflow.items": ("components", "Overflow Menu Structure", "groups", r"max (\d+)"),
    "overflow.group_label": ("components", "Overflow Menu Group Structure", "label", r"1-(\d+)"),
    "menu_item.label": ("components", "Menu Action Item Structure", "label", r"1-(\d+)"),
    "menu_item.description": ("components", "Menu Action Item Structure", "description", r"1-(\d+)"),
    "menu_item.url": ("components", "Menu Action Item Structure", "url", r"max (\d+)"),
    "modal.custom_id": ("interactions", "Modal", "custom_id", r"1-(\d+)"),
    "modal.title": ("interactions", "Modal", "title", r"max (\d+)"),
    "modal.components": ("interactions", "Modal", "components", r"Between 1 and (\d+)"),
    "autocomplete.choices": ("interactions", "Autocomplete", "choices", r"max of (\d+)"),
    "interaction.first_answer_seconds": ("interactions", "Interaction Callback", None, r"within (\d+) seconds"),
    "interaction.token_minutes": ("interactions", "Interaction Callback", None, r"valid for \*\*(\d+) minutes"),
    "interaction.user_install_followups": ("interactions", "Create Followup Message", None, r"limited to (\d+) followup"),
    "command.name": ("commands", "Application Command Structure", "name", r"1-(\d+)"),
    "command.description": ("commands", "Application Command Structure", "description", r"1-(\d+)"),
    "command.options": ("commands", "Application Command Structure", "options", r"max of (\d+)"),
    "command.choices": ("commands", "Application Command Option Structure", "choices", r"max (\d+)"),
    "command.string_length": ("commands", "Application Command Option Structure", "max_length", r"maximum of (\d+)"),
    "command.choice_name": ("commands", "Application Command Option Choice Structure", "name", r"1-(\d+)"),
    "command.choice_value": ("commands", "Application Command Option Choice Structure", "value", r"up to (\d+)"),
    "command.total_characters": ("commands", "Slash Commands", None, r"maximum of (\d+) characters"),
    "command.slash_count": ("commands", "Registering a Command", None, r"(\d+) global `CHAT_INPUT`"),
    "command.user_count": ("commands", "Registering a Command", None, r"(\d+) global `USER`"),
    "command.message_count": ("commands", "Registering a Command", None, r"(\d+) global `MESSAGE`"),
    "command.creates_per_day": ("commands", "Registering a Command", None, r"rate limit of (\d+) application command creates"),
    "poll.question": ("poll", None, None, r"is (\d+) for the question"),
    "poll.answer": ("poll", None, None, r"and (\d+) for any answer"),
    "poll.answers": ("poll", None, None, r"maximum of (\d+) answers"),
    "poll.days": ("poll", None, None, r"up to (\d+) days"),
    "gateway.events_per_minute": ("gateway", "Rate Limiting", None, r"Apps can send (\d+) "),
    "gateway.guilds_per_shard": ("gateway", "Sharding", None, r"maximum of ([\d,]+) guilds"),
    "rate.global_per_second": ("rates", "Global Rate Limit", None, r"up to (\d+) requests per second"),
    "rate.invalid_per_10_minutes": ("rates", "Invalid Request Limit aka Cloudflare bans", None, r"\*\*([\d,]+) per 10 minutes"),
}


def limits(docs):
    out, broken = {}, []
    for name, (key, heading, field, pattern) in LIMITS.items():
        try:
            text = docs[key]
            if field:
                text = row(text, heading, field)
            elif heading:
                text = section(text, heading)
            m = re.search(pattern, text)
            if not m:
                raise DocsChanged(f"'{pattern}' does not match")
            out[name] = number(m.group(1))
        except DocsChanged as exc:
            broken.append(f"{name}: {exc}")
    if broken:
        raise DocsChanged("limits not found:\n  " + "\n  ".join(broken))
    types = {}
    for cells in table(docs["components"], "Component Types"):
        usage = sorted(x.strip().lower() for x in cells[4].split(","))
        types[cells[0]] = {"name": cells[1], "usage": usage}
    return {"limits": out, "component_types": types, "children": children(docs, types)}


# Which components may sit inside which. Name used here: heading of the table in the docs.
CHILD_TABLES = {
    "row": "Action Row Child Components",
    "section": "Section Child Components",
    "accessory": "Section Accessory Components",
    "container": "Container Child Components",
    "collapsible": "Collapsible Item Child Components",
    "label": "Label Child Components",
}


def children(docs, types):
    by_name = {v["name"]: int(k) for k, v in types.items()}
    out = {}
    for key, heading in CHILD_TABLES.items():
        found = sorted({by_name[c] for cells in table(docs["components"], heading) for c in cells if c in by_name})
        if not found:
            raise DocsChanged(f"no component names under '{heading}'")
        out[key] = found
    return out


BUILDERS = {"permissions.json": permissions, "intents.json": intents, "errors.json": errors, "limits.json": limits}


def build(docs, commit):
    source = {"repo": f"https://github.com/{REPO}", "commit": commit, "license": "CC BY-SA 4.0",
              "note": "Generated by tools/refresh_data.py from the official Discord docs. Do not edit by hand."}
    return {name: {"source": source, **fn(docs)} for name, fn in BUILDERS.items()}


def dump(data):
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def current_commit():
    with open(os.path.join(SHARED, "limits.json"), encoding="utf-8") as fh:
        return json.load(fh)["source"]["commit"]


def differences(old, new, path=""):
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(set(old) | set(new), key=str):
            if key == "source":
                continue
            yield from differences(old.get(key), new.get(key), f"{path}.{key}" if path else str(key))
    elif isinstance(old, list) and isinstance(new, list):
        key = "name"
        yield from differences({x[key]: x for x in old if isinstance(x, dict)} or {str(x): 1 for x in old},
                               {x[key]: x for x in new if isinstance(x, dict)} or {str(x): 1 for x in new}, path)
    elif old != new:
        yield f"{path}: {old!r} is now {new!r}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--docs", help="folder with a clone of discord-api-docs (default: download)")
    ap.add_argument("--commit", help="commit of the docs to use")
    ap.add_argument("--check", action="store_true", help="only compare, exit 1 when something changed")
    ap.add_argument("--pinned", action="store_true", help="use the commit the current files came from")
    args = ap.parse_args(argv)
    commit = args.commit or (current_commit() if args.pinned else None)
    if args.docs and not commit:
        head = os.path.join(args.docs, ".git", "HEAD")
        with open(head, encoding="utf-8") as fh:
            ref = fh.read().strip()
        if ref.startswith("ref: "):
            with open(os.path.join(args.docs, ".git", *ref[5:].split("/")), encoding="utf-8") as fh:
                ref = fh.read().strip()
        commit = ref
    try:
        commit = commit or newest_commit()
        files = build(load_docs(args.docs, commit), commit)
    except DocsChanged as exc:
        print(f"the docs changed in a place this tool reads: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"cannot download the docs: {exc}", file=sys.stderr)
        return 2
    changed = 0
    for name, data in files.items():
        path = os.path.join(SHARED, name)
        old = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                old = json.load(fh)
        for line in differences({k: v for k, v in old.items()}, data):
            changed += 1
            print(f"{name}: {line}")
        if not args.check:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(dump(data))
    print(f"docs commit {commit[:12]}: {changed} differences" + ("" if args.check else ", files written"))
    return 1 if args.check and changed else 0


if __name__ == "__main__":
    sys.exit(main())
