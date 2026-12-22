#!/usr/bin/env python3
"""Start real broken bots against the fake Discord and check two things for each:
the fake reports the mistake, and the error doctor names it from the bot's own log.

  broken_bots.py js             needs discord.js   (NODE_PATH or node_modules)
  broken_bots.py py             needs discord.py
  broken_bots.py js --record    also store the cleaned logs as fixtures for the unit tests
"""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAKE = os.path.join(ROOT, "skills", "discord-bot-testing", "scripts", "fake_discord.py")
DOCTOR = os.path.join(ROOT, "skills", "discord-error-doctor", "scripts", "error_doctor.py")
BOTS = os.path.join(ROOT, "tests", "bots")
GO = ["--do", "/go"]
# bug: (languages, arguments for the fake, text in its transcript, first diagnosis of the error doctor)
CASES = {
    "late": ("js py", GO, "10062 Unknown interaction: answered after 3.3 s", "unknown-interaction"),
    "twice": ("js py", GO, "40060 Interaction has already been acknowledged", "already-acknowledged"),
    "replied": ("js py", GO, 'answers after', "already-acknowledged"),
    "notreplied": ("js py", GO, "NO ANSWER", "not-replied"),
    "forbidden": ("js py", GO, "50013 Missing Permissions: needs BAN_MEMBERS", "missing-permissions"),
    "access": ("js py", GO, "50001 Missing Access: the bot needs VIEW_CHANNEL in #staff", "missing-access"),
    "body": ("js py", GO, "embeds[0].fields[0].name: This field is required", "invalid-form-body"),
    "customid": ("js py", GO, "custom id cannot be duplicated", "invalid-form-body"),
    "empty": ("js py", GO, "50006 Cannot send an empty message", "empty-message"),
    "builder": ("js", GO, "NO ANSWER", "builder-validation"),
    "modal": ("js", GO, "deferred but never edited", "already-acknowledged"),
    "silent": ("js py", GO, "NO ANSWER within 3 s", None),
    "notintree": ("py", GO, "NO ANSWER", "command-not-found"),
    "nocommand": ("js py", GO, "has registered no commands at all", None),
    "badtoken": ("js py", ["--bad-token"], "the bot stopped before it was online", "bad-token"),
    "privileged": ("js py", ["--portal-intents", ""], "4014: the bot asks for a privileged intent", "privileged-intent"),
    "nointents": ("js py", [], "the bot stopped before it was online", "no-intents"),
    "notoken": ("js py", [], "the bot stopped before it was online", "bad-token"),
    "ready": ("js", [], "PASS", "ready-renamed"),
}


def clean(text, suffix):
    """Take machine specific parts out of a log."""
    text = re.sub(r"(?:/[\w.@+-]+)+/(?=(?:node_modules|site-packages)/)", "/app/", text)
    text = text.replace(BOTS + "/", "/app/").replace(ROOT, "/skills")
    text = re.sub(r"(?:/[\w.-]+)+/lib/python3\.\d+/", "/usr/lib/python3/", text)
    text = re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1:8787", text)
    text = re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", "2026-01-01 12:00:00", text)
    text = re.sub(r"\(node:\d+\)", "(node:1)", text)
    return re.sub(r"\b1[4-9]\d{17}\b", "900000000000000999", text)


def run(lang, bug):
    _langs, args, expected, diagnosis = CASES[bug]
    command = ["node", "broken.js"] if lang == "js" else [sys.executable, "broken.py"]
    with tempfile.TemporaryDirectory() as tmp:
        log = os.path.join(tmp, "bot.log")
        fake = subprocess.run([sys.executable, FAKE, "run", "--log-file", log, "--env", f"BUG={bug}", "--cwd", BOTS, *args, "--", *command],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
        doctor = subprocess.run([sys.executable, DOCTOR, log, "--json"], capture_output=True, text=True, timeout=30)
        with open(log, encoding="utf-8") as fh:
            text = clean(fh.read(), lang)
    problems = []
    if fake.returncode != (0 if bug == "ready" else 1):
        problems.append(f"exit code {fake.returncode}")
    if expected not in fake.stdout:
        problems.append(f"the fake did not say: {expected}")
    found = [f["id"] for f in json.loads(doctor.stdout)]
    if (found[0] if found else None) != diagnosis:
        problems.append(f"the error doctor says {found}, expected {diagnosis}")
    return bug, problems, fake.stdout + fake.stderr, text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lang", choices=["js", "py"])
    ap.add_argument("--record", metavar="FOLDER", nargs="?", const=os.path.join(ROOT, "tests", "fixtures", "logs"))
    args = ap.parse_args()
    bugs = [b for b, case in CASES.items() if args.lang in case[0].split()]
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for bug, problems, out, log in pool.map(lambda b: run(args.lang, b), bugs):
            print(f"{'FAIL' if problems else 'ok':5}{args.lang} {bug}: {'; '.join(problems) or CASES[bug][3] or 'reported by the fake'}")
            if problems:
                failed += 1
                print(out)
            if args.record:
                with open(os.path.join(args.record, f"{args.lang}-{bug}.log"), "w", encoding="utf-8") as fh:
                    fh.write(log)
    print(f"{len(bugs) - failed} of {len(bugs)} broken bots diagnosed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
