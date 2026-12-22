#!/usr/bin/env python3
"""Test a Discord bot without a token and without touching Discord.

Starts a small fake Discord on this computer, starts your bot against it, plays
the user and prints what the bot answered. Works with unchanged discord.js 14
and discord.py 2 bots.

  fake_discord.py run --do "/ping" -- node src/index.js
  fake_discord.py run --do "/ping" --do "click Again" --do 'expect "Pong"' -- python3 bot.py
  fake_discord.py run --before "npm run deploy" --scenario tests/bot.scenario -- npm start
  fake_discord.py run -- python3 bot.py          steps come from standard input, one per line
  fake_discord.py serve --port 8787              only the server, prints the variables to start a bot by hand

Steps:
  /command sub option:value     type /command option:par      click Label-or-custom_id
  select Placeholder value      submit field=value ...        menu user "Name" Ben
  say text                      react EMOJI                   join Name
  as Ben (or Ada, the owner)    in staff                      wait 2      restart
  expect "text"                 expect private "text"         expect form "Title"
  expect choices "text"         expect error 50013            expect no-answer     expect not ...

Exit code 0: every step worked, 2: wrong usage, 1: a step or an expectation failed,
the bot crashed or did not handle an exception, or there was an API error or a missing
answer that no "expect error" or "expect no-answer" asked for.
Python 3.9 or newer, standard library only.
"""
import argparse
import asyncio
import json
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakediscord import permissions  # noqa: E402
from fakediscord.runner import Runner, StepError, bot_env  # noqa: E402
from fakediscord.server import DEFAULT_PERMISSIONS, PRIVILEGED, FakeDiscord  # noqa: E402


def make_server(args):
    perms = DEFAULT_PERMISSIONS | permissions.parse_names(n for n in args.bot_permissions.split(",") if n)
    portal = PRIVILEGED if args.portal_intents is None else [n.strip().upper() for n in args.portal_intents.split(",") if n.strip()]
    wrong = set(portal) - set(PRIVILEGED)
    if wrong:
        raise ValueError(f"--portal-intents takes {', '.join(PRIVILEGED)}, not {', '.join(wrong)}")
    return FakeDiscord(bot_permissions=perms, portal_intents=portal, accept_token=not args.bad_token, shards=args.shards)


async def run(args):
    server = await make_server(args).start(args.port)
    lines = []

    def out(line):
        lines.append(line)
        if not args.json:
            print(line, flush=True)

    runner = Runner(server, args.command, env=args.env, cwd=args.cwd, before=args.before, out=out,
                    start_timeout=args.start_timeout, answer_timeout=args.answer_timeout)
    steps = list(args.do)
    if args.scenario:
        with open(args.scenario, encoding="utf-8") as fh:
            steps = fh.read().splitlines() + steps
    failed, current = "", ""
    try:
        await runner.start()
        if steps:
            for current in steps:
                await runner.step(current)
        else:
            if sys.stdin.isatty():
                print("type a step and press Enter, for example /ping, empty line to stop", file=sys.stderr)
            loop = asyncio.get_running_loop()
            while True:
                current = (await loop.run_in_executor(None, sys.stdin.readline)).strip()
                if not current:
                    break
                try:
                    await runner.step(current)
                except StepError as exc:
                    if not sys.stdin.isatty():
                        raise
                    out(f"FAILED    {exc}")
    except StepError as exc:
        failed = str(exc)
        out(f"FAILED    {current + ': ' if current and current not in failed else ''}{failed}")
    except asyncio.TimeoutError:
        failed = f"'{args.before}' did not finish within 60 s"
        out(f"FAILED    {failed}")
    finally:
        await runner.quiet(0.1)
        ended = runner.process and runner.process.returncode is not None
        await runner.stop_bot()
        runner.flush()
        await server.stop()
    if not failed and ended:
        failed = f"the bot stopped by itself, exit code {runner.process.returncode}"
        out(f"FAILED    {failed}")
    if any(line.startswith("Traceback") for line in runner.lines) and any("Ignoring exception in" in line for line in runner.lines):
        runner.problems.append("the bot raised an exception that nobody handled")      # printed by discord.py
    if not failed and runner.problems:
        failed = "; ".join(dict.fromkeys(runner.problems))
        out(f"FAILED    {failed}")
    threw = any(re.match(r"Traceback \(most recent call last\)|\s+at .+:\d+:\d+\)?$", line.strip(" |") if "Traceback" in line else line) for line in runner.lines)
    if threw and not failed:
        out("note      the bot printed an exception, read the bot log")
    for gap in sorted(set(server.unsupported)):
        out(f"note      the fake Discord does not support: {gap}. That is a gap of the fake, not a bug of the bot")
    errors = [e for e in server.events if e["kind"] == "error"]
    if runner.lines and args.log_lines > 0 and (failed or threw or args.show_log):
        out("bot log:")
        for line in runner.lines[-args.log_lines:]:
            out(f"  {line}")
    result = "FAIL" if failed else "PASS"
    out(f"{result}      {runner.steps} step{'s' if runner.steps != 1 else ''}, {runner.checks} check{'s' if runner.checks != 1 else ''}, "
        f"{len(errors)} API error{'s' if len(errors) != 1 else ''}")
    if args.log_file:
        with open(args.log_file, "w", encoding="utf-8") as fh:
            fh.write("\n".join(runner.lines) + "\n")
    if args.json:
        print(json.dumps({"ok": not failed, "failed": failed, "transcript": lines, "unsupported": sorted(set(server.unsupported)),
                          "errors": [{k: e[k] for k in ("code", "text", "detail", "method", "path")} for e in errors],
                          "bot_log": runner.lines[-args.log_lines:]}, indent=2, ensure_ascii=False))
    return 1 if failed else 0


async def serve(args):
    server = await make_server(args).start(args.port)
    env = bot_env(server)
    print(f"fake Discord on {server.api_url}, stop with Ctrl+C. Start the bot in another terminal with:")
    for name in ("DISCORD_TOKEN", "FAKE_DISCORD_API", "FAKE_DISCORD_GATEWAY", "PYTHONPATH", "NODE_OPTIONS"):
        print(f"export {name}={shlex.quote(env[name])}")
    sys.stdout.flush()
    seen = 0
    try:
        while True:
            await server.changed.wait()
            server.changed.clear()
            for e in server.events[seen:]:
                print(json.dumps({k: v for k, v in e.items() if isinstance(v, (str, int, float, list, tuple))}, ensure_ascii=False), flush=True)
            seen = len(server.events)
    finally:
        await server.stop()


def parse(argv):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = []
    if "--" in argv:
        cut = argv.index("--")
        argv, command = argv[:cut], argv[cut + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, text in (("run", "start a bot and do steps"), ("serve", "only the server")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--port", type=int, default=0, help="default: any free port")
        p.add_argument("--bot-permissions", default="", metavar="NAMES", help="more permissions for the bot role, for example BAN_MEMBERS,MANAGE_MESSAGES")
        p.add_argument("--portal-intents", metavar="NAMES", help="privileged intents that are on in the Developer Portal, default all, \"\" for none")
        p.add_argument("--bad-token", action="store_true", help="refuse the token, to see how the bot reacts")
        p.add_argument("--shards", type=int, default=1, help="shard count that GET /gateway/bot recommends")
        if name == "run":
            p.add_argument("--do", action="append", default=[], metavar="STEP", help="one step, can be repeated")
            p.add_argument("--scenario", metavar="FILE", help="file with one step per line, # starts a comment")
            p.add_argument("--before", metavar="COMMAND", help="run this first in the same environment, for example the command deploy script")
            p.add_argument("--env", action="append", default=[], metavar="NAME=VALUE", help="variable for the bot, {token} {app_id} {guild_id} are filled in")
            p.add_argument("--cwd", help="folder to start the bot in")
            p.add_argument("--start-timeout", type=float, default=30.0, metavar="SECONDS")
            p.add_argument("--answer-timeout", type=float, default=20.0, metavar="SECONDS", help="how long to wait for a deferred answer")
            p.add_argument("--show-log", action="store_true", help="print the output of the bot also when everything worked")
            p.add_argument("--log-lines", type=int, default=30, metavar="N")
            p.add_argument("--log-file", metavar="FILE", help="write everything the bot printed to this file")
            p.add_argument("--json", action="store_true", help="machine readable result")
    args = ap.parse_args(argv)
    args.command = command
    if args.cmd == "run" and not command:
        ap.error("put the command that starts your bot after --, for example: -- node src/index.js")
    return args


def main(argv=None):
    args = parse(argv)
    try:
        return asyncio.run(run(args) if args.cmd == "run" else serve(args))
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
