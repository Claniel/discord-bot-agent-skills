#!/usr/bin/env python3
"""Copy the shared scripts and data into every skill that uses them.

A skill has to work alone, some people install only one. So each skill carries
its own copy, and shared/ is the only place to edit.

  sync_shared.py            write the copies
  sync_shared.py --check    only compare, exit code 1 when a copy differs (CI)
"""
import argparse
import filecmp
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAKE = "discord-bot-testing/scripts/fakediscord"
COPIES = {
    "check_payload.py": ["discord-slash-commands/scripts", "discord-components/scripts", FAKE],
    "limits.json": ["discord-slash-commands/scripts", "discord-components/scripts", FAKE],
    "permissions.py": ["discord-permissions/scripts", "discord-bot-setup/scripts", FAKE],
    "permissions.json": ["discord-permissions/scripts", "discord-bot-setup/scripts", FAKE],
    "intents.json": ["discord-bot-setup/scripts", FAKE],
    "errors.json": ["discord-error-doctor/scripts"],
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    different = 0
    for name, folders in COPIES.items():
        source = os.path.join(ROOT, "shared", name)
        for folder in folders:
            target = os.path.join(ROOT, "skills", folder, name)
            if os.path.exists(target) and filecmp.cmp(source, target, shallow=False):
                continue
            different += 1
            print(f"{'differs' if args.check else 'copied'}: skills/{folder}/{name}")
            if not args.check:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy2(source, target)
    if args.check and different:
        print("run tools/sync_shared.py")
        return 1
    print("all copies are up to date" if not different else f"{different} files copied")
    return 0


if __name__ == "__main__":
    sys.exit(main())
