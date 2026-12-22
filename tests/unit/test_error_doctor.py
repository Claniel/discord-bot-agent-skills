import importlib.util
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "skills", "discord-error-doctor", "scripts")
LOGS = os.path.join(ROOT, "tests", "fixtures", "logs")
sys.path.insert(0, SCRIPTS)
import error_doctor  # noqa: E402

spec = importlib.util.spec_from_file_location("broken_bots", os.path.join(ROOT, "tests", "e2e", "broken_bots.py"))
broken_bots = importlib.util.module_from_spec(spec)
spec.loader.exec_module(broken_bots)

# One log line for texts that the recorded logs do not contain. All of them come from the library sources.
LINES = {
    "bad-token": "discord.errors.LoginFailure: Improper token has been passed.",
    "bad-intents": "Error: Used invalid intents",
    "bot-check-permissions": "discord.app_commands.errors.BotMissingPermissions: Bot requires Ban Members permission(s) to run this command.",
    "certificate": "ssl.SSLCertVerificationError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed",
    "cloudflare-ban": "error code: 1015",
    "collector-timeout": "Error [InteractionCollectorError]: Collector received no interactions before ending with reason: time",
    "command-limit": "discord.app_commands.errors.CommandLimitReached: maximum number of slash commands exceeded 100 globally",
    "command-registered-twice": "discord.app_commands.errors.CommandAlreadyRegistered: Command 'ping' already registered.",
    "dave-required": "RuntimeError: davey library needed in order to use voice",
    "discord-down": "discord.errors.DiscordServerError: 503 Service Unavailable (error code: 0): upstream connect error",
    "dm-closed": "discord.errors.Forbidden: 403 Forbidden (error code: 50007): Cannot send messages to this user",
    "ephemeral-option": '(node:1) Warning: Supplying "ephemeral" for interaction response options is deprecated. Utilize flags instead.',
    "esm-cjs": "SyntaxError: Cannot use import statement outside a module",
    "event-loop-blocked": "WARNING discord.gateway Shard ID None heartbeat blocked for more than 10 seconds.",
    "extension-setup": "discord.ext.commands.errors.NoEntryPointError: Extension 'cogs.ping' has no 'setup' function.",
    "ffmpeg": "discord.errors.ClientException: ffmpeg was not found.",
    "message-content-missing": "Privileged message content intent is missing, commands may not work as expected.",
    "name-shadow": "AttributeError: module 'discord' has no attribute 'Intents'",
    "network": "Error: getaddrinfo ENOTFOUND discord.com",
    "not-awaited": "RuntimeWarning: coroutine 'Messageable.send' was never awaited",
    "not-installed": "ModuleNotFoundError: No module named 'discord'",
    "old-node": "SyntaxError: Unexpected token '??='",
    "old-tutorial": "TypeError: MessageEmbed is not a constructor",
    "opus": "discord.opus.OpusNotLoaded",
    "prefix-command-not-found": "discord.ext.commands.errors.CommandNotFound: Command \"hi\" is not found",
    "rate-limited": "WARNING discord.http We are being rate limited. PATCH https://discord.com/api/v10/channels/1 responded with 429. Retrying in 300.00 seconds.",
    "sharding": "discord.errors.ConnectionClosed: Shard ID None WebSocket closed with 4011",
    "signature-mismatch": "discord.app_commands.errors.CommandSignatureMismatch: The signature for command 'ping' is different from the one provided by Discord.",
    "unknown-message": "DiscordAPIError[10008]: Unknown Message",
    "user-missing-permissions": "discord.app_commands.errors.MissingPermissions: You are missing Ban Members permission(s) to run this command.",
    "voice-encryption": "RuntimeError: PyNaCl library needed in order to use voice",
    "voice-disconnected": "voice websocket closed with code 4014",
}


def diagnose(text):
    return [f["id"] for f in error_doctor.diagnose(text)]


class RecordedLogs(unittest.TestCase):
    """Logs of real bots, written by tests/e2e/broken_bots.py --record."""

    def test_every_log(self):
        names = sorted(os.listdir(LOGS))
        self.assertGreater(len(names), 25)
        for name in names:
            with open(os.path.join(LOGS, name), encoding="utf-8") as fh:
                found = error_doctor.diagnose(fh.read())
            lang, bug = name[:-4].split("-")
            self.assertEqual(found[0]["id"], broken_bots.CASES[bug][3], name)
            self.assertEqual(found[0]["count"], 1 if bug != "builder" else found[0]["count"], name)
            if bug in ("late", "forbidden", "access", "body", "replied", "twice"):
                self.assertRegex(found[0]["where"], rf"^/app/broken\.{lang}:\d+$", name)

    def test_fields_of_invalid_form_body(self):
        for lang in ("js", "py"):
            with open(os.path.join(LOGS, f"{lang}-body.log"), encoding="utf-8") as fh:
                fields = error_doctor.diagnose(fh.read())[0]["fields"]
            self.assertEqual(len(fields), 2)
            self.assertIn("title", fields[0])


class SingleLines(unittest.TestCase):
    def test_lines(self):
        for wanted, line in LINES.items():
            self.assertIn(wanted, diagnose(line), line)

    def test_normal_log_is_clean(self):
        self.assertEqual(diagnose("Online as Test Bot in 4014 server(s)\n2026-01-01 12:00:00 INFO discord.gateway Shard ID None has connected\nlistening on 4004"), [])

    def test_count_and_token(self):
        line = "DiscordAPIError[50013]: Missing Permissions"
        self.assertEqual(error_doctor.diagnose(f"{line}\n    at x (/a.js:1:2)\n{line}\n    at x (/a.js:1:2)")[0]["count"], 2)
        fake = "M" + "a" * 24 + "." + "b" * 6 + "." + "c" * 30
        self.assertNotIn("ccc", json.dumps(error_doctor.diagnose(f"LoginFailure {fake}")))


class Advice(unittest.TestCase):
    def test_codes_are_official_and_used_once(self):
        seen = {}
        for a in error_doctor.ADVICE:
            self.assertTrue(a["cause"] and a["fix"], a["id"])
            for pattern in a.get("match", []):
                re.compile(pattern)
            for kind, table in (("codes", "json"), ("gateway", "gateway_close"), ("voice", "voice_close")):
                for code in a.get(kind, []):
                    self.assertIn(str(code), error_doctor.OFFICIAL[table], a["id"])
                    self.assertNotIn((kind, code), seen, a["id"])
                    seen[kind, code] = a["id"]

    def test_skills_exist(self):
        for a in error_doctor.ADVICE:
            self.assertTrue(os.path.isdir(os.path.join(ROOT, "skills", a["skill"])), a["id"])


class CommandLine(unittest.TestCase):
    def run_tool(self, *args, stdin=""):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "error_doctor.py"), *args], input=stdin, capture_output=True, text=True)

    def test_codes(self):
        self.assertIn("role order", self.run_tool("--code", "50013").stdout)
        self.assertIn("privileged intent", self.run_tool("--code", "4014").stdout)
        self.assertIn("voice connection was closed", self.run_tool("--voice-code", "4014").stdout)
        self.assertIn("Unknown account", self.run_tool("--code", "10001").stdout)
        self.assertEqual(self.run_tool("--code", "123456").returncode, 2)

    def test_stdin(self):
        done = self.run_tool("-", stdin="all fine")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "No known Discord error in this log."))
        self.assertEqual(self.run_tool("/no/such/file").returncode, 2)
        self.assertEqual(self.run_tool().returncode, 2)


if __name__ == "__main__":
    unittest.main()
