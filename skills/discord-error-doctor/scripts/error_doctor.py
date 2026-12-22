#!/usr/bin/env python3
"""Find Discord errors in a bot log and say what they mean and how to fix them.

  error_doctor.py bot.log              read a log file
  node index.js 2>&1 | error_doctor.py -
  error_doctor.py --code 50013         look up one code (JSON error, HTTP status or gateway close code)
  error_doctor.py --voice-code 4014    voice close codes have other meanings than gateway close codes
  error_doctor.py bot.log --json

Knows the errors of the Discord API, the gateway, discord.js and discord.py.
Prints the line of your own code that led to the error when the log has a
stack trace. Exit code 0: nothing found, 1: something found, 2: wrong usage.

The codes come from errors.json, generated from the official docs, the advice
is in advice.json. Standard library only.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "errors.json"), encoding="utf-8") as _fh:
    OFFICIAL = json.load(_fh)
with open(os.path.join(HERE, "advice.json"), encoding="utf-8") as _fh:
    ADVICE = json.load(_fh)["advice"]

ANSI = re.compile(r"\x1b\[[0-9;]*m")
TOKEN = re.compile(r"[MNO][\w-]{23,27}\.[\w-]{6}\.[\w-]{27,}")
# Where the numbers appear. Groups: the code.
API = [re.compile(r"DiscordAPIError\[(\d+)\]"), re.compile(r"\(error code: (\d+)\)"), re.compile(r"\b(?:rawError|\"code\")\W[^\n]{0,80}?\b(\d{5,6})\b")]
HTTP = [re.compile(r"\bHTTPError\[(\d{3})\]"), re.compile(r"\b(\d{3}) (?:Unauthorized|Too Many Requests|Bad Gateway|Service Unavailable|Gateway Time-?out|Internal Server Error)\b")]
VOICE = [re.compile(r"voice[^\n]{0,120}?\b(40[0-2]\d)\b", re.I)]
GATEWAY = [re.compile(r"\b(?:closed with|close code|closed with code|code:?|Code) ?(40[0-1]\d)\b")]
# Frames that are not the user's code.
FOREIGN = re.compile(r"node_modules|site-packages|dist-packages|node:|<frozen|/lib/python3|\\lib\\|fake-discord\.cjs|sitecustomize\.py", re.I)
JS_FRAME = re.compile(r"^\s+at (?:.*?\()?((?:file://)?[^()\s][^()]*?):(\d+):\d+\)?\s*$")
PY_FRAME = re.compile(r'^\s*(?:\|\s*)*File "([^"]+)", line (\d+)')
FIELD = re.compile(r"^(?:In )?((?:[a-z_]+|\d+)(?:[.\[][\w\]]+)*)(\[[A-Z_]+\])?: (.+)$")


def by(kind, code):
    return next((a for a in ADVICE if code in a.get(kind, [])), None)


def own_frame(lines, index, reach=40):
    """The user's own line in the stack trace around lines[index]."""
    js = next((m for m in map(JS_FRAME.match, lines[index:index + reach]) if m and not FOREIGN.search(m.group(1))), None)
    if js:
        return f"{js.group(1).replace('file://', '')}:{js.group(2)}"
    found = ""
    for m in map(PY_FRAME.match, lines[max(0, index - reach):index]):     # Python prints the deepest call last
        if m and not FOREIGN.search(m.group(1)):
            found = f"{m.group(1)}:{m.group(2)}"
    return found


def fields_after(lines, index):
    out = []
    for line in lines[index + 1:index + 12]:
        m = FIELD.match(line.strip())
        if not m:
            break
        out.append(f"{m.group(1)}: {m.group(3)}")
    return out


def shown(line):
    return TOKEN.sub("(token removed)", line.strip())[:200]


def same_error(lines, first, second):
    """True when two hits belong to one printed error: its details, or a chained Python traceback."""
    quoted = lines[first][:1].isspace() and second - first <= 6       # the source line above the message
    return first == second or quoted or lines[second][:1].isspace() or any(
        "direct cause of the following" in line or "During handling of the above" in line for line in lines[first:second])


def lookup(code, voice=False):
    """One finding for a bare number."""
    text = str(code)
    if voice:
        official = OFFICIAL["voice_close"].get(text)
        return official and make(by("voice", code), f"voice close code {code}", official["name"])
    if text in OFFICIAL["json"]:
        return make(by("codes", code), f"API error {code}", OFFICIAL["json"][text])
    if text in OFFICIAL["gateway_close"]:
        return make(by("gateway", code), f"gateway close code {code}", OFFICIAL["gateway_close"][text]["name"])
    if text in OFFICIAL["voice_close"]:
        return lookup(code, voice=True)
    if text in OFFICIAL["http"] or by("http", code):
        return make(by("http", code), f"HTTP {code}", OFFICIAL["http"].get(text, "server error"))
    return None


def make(advice, label, official=""):
    base = advice or {"id": "", "title": official, "cause": "", "fix": ["Search the code in https://discord.com/developers/docs/topics/opcodes-and-status-codes and read the lines around the error."]}
    return {"id": base["id"] or label.replace(" ", "-").lower(), "label": label, "official": official, "title": base["title"], "cause": base["cause"],
            "fix": base["fix"], "skill": base.get("skill", ""), "count": 1, "line": None, "text": "", "where": "", "fields": []}


def diagnose(text):
    """Every different problem in a log, in the order of first appearance."""
    lines = ANSI.sub("", text).splitlines()
    joined, starts, pos = "\n".join(lines), [], 0
    for line in lines:
        starts.append(pos)
        pos += len(line) + 1
    hits = []       # (line index, finding, end of the match)

    def line_of(offset):
        low, high = 0, len(starts) - 1
        while low < high:
            mid = (low + high + 1) // 2
            low, high = (mid, high) if starts[mid] <= offset else (low, mid - 1)
        return low

    for patterns, voice in ((API, False), (HTTP, False), (VOICE, True), (GATEWAY, False)):
        for pattern in patterns:
            for m in pattern.finditer(joined):
                code = int(m.group(1))
                if patterns is GATEWAY and any(h[0] == line_of(m.start()) and h[1]["label"].startswith("voice") for h in hits):
                    continue
                if (patterns is API and code == 0) or (patterns is HTTP and not by("http", code)):
                    continue
                finding = lookup(code, voice)
                if finding:
                    hits.append((line_of(m.start()), finding))
    for advice in ADVICE:
        for pattern in advice.get("match", []):
            for m in re.finditer(pattern, joined):
                hits.append((line_of(m.start()), make(advice, m.group(0).splitlines()[0][:60])))
    hits.sort(key=lambda h: h[0])
    found, last = {}, {}
    for index, f in hits:
        old = found.get(f["id"])
        if old:
            if lines[old["line"] - 1][:1].isspace() and not lines[index][:1].isspace():
                old.update(line=index + 1, text=shown(lines[index]))     # the first hit was the source line that Node.js prints above
            elif not same_error(lines, last[f["id"]], index):
                old["count"] += 1
            last[f["id"]] = index
            continue
        f.update(line=index + 1, text=shown(lines[index]), where=own_frame(lines, index), fields=fields_after(lines, index) if f["id"] == "invalid-form-body" else [])
        found[f["id"]], last[f["id"]] = f, index
    # A Node.js crash and a failed command are consequences, they come after the cause.
    return sorted(found.values(), key=lambda f: f["id"] in ("unhandled-error-event", "extension-failed"))


def show(finding, out=print):
    times = f", {finding['count']} times" if finding["count"] > 1 else ""
    out(f"{finding['label']}: {finding['title']}{times}")
    if finding["text"]:
        out(f"  log line {finding['line']}: {finding['text']}")
    elif finding["official"]:
        out(f"  Discord says: {finding['official']}")
    if finding["where"]:
        here = os.path.join(os.getcwd(), "")
        out(f"  your code: {finding['where'][len(here):] if finding['where'].startswith(here) else finding['where']}")
    for field in finding["fields"]:
        out(f"  field {field}")
    if finding["cause"]:
        out(f"  Why: {finding['cause']}")
    for step in finding["fix"]:
        out(f"  Fix: {step}")
    if finding["skill"]:
        out(f"  More: skill {finding['skill']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", help="log file, - for standard input")
    ap.add_argument("--code", type=int, help="look up one code")
    ap.add_argument("--voice-code", type=int, help="look up one voice close code")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if args.code is not None or args.voice_code is not None:
        finding = lookup(args.code) if args.code is not None else lookup(args.voice_code, voice=True)
        if not finding:
            print("this code is not in the official lists", file=sys.stderr)
            return 2
        found = [finding]
    elif args.file:
        try:
            with (sys.stdin if args.file == "-" else open(args.file, encoding="utf-8", errors="replace")) as fh:
                found = diagnose(fh.read())
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    else:
        ap.error("give a log file or --code")
    if args.json:
        print(json.dumps(found, indent=2, ensure_ascii=False))
    elif not found:
        print("No known Discord error in this log.")
    else:
        for i, finding in enumerate(found):
            if i:
                print()
            show(finding)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
