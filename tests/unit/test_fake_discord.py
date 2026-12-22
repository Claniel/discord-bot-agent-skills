"""The fake Discord with a bot that needs no library (tests/bots/mini.py). The real libraries run in tests/e2e."""
import json
import os
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAKE = os.path.join(ROOT, "skills", "discord-bot-testing", "scripts", "fake_discord.py")
MINI = os.path.join(ROOT, "tests", "bots", "mini.py")
sys.path.insert(0, os.path.dirname(FAKE))
from fakediscord import wire  # noqa: E402


def run(*steps, options=(), env=(), bot=(sys.executable, MINI), stdin=""):
    args = [sys.executable, FAKE, "run", *options]
    for item in env:
        args += ["--env", item]
    for step in steps:
        args += ["--do", step]
    return subprocess.run([*args, "--", *bot], input=stdin, capture_output=True, text=True, timeout=60)


class Conversation(unittest.TestCase):
    def test_whole_conversation(self):
        done = run("/echo text:hello", 'expect "echo hello"', "type /echo text:he", 'expect choices "he!"', "/form", 'expect form "Form"',
                   "submit name=Mia", 'expect private "got Mia"', "expect not public Mia")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("PASS      4 steps, 5 checks, 0 API errors", done.stdout)
        self.assertIn("bot       defers after", done.stdout)

    def test_double_answer_and_long_follow_up(self):
        done = run("/go")
        self.assertEqual(done.returncode, 1)
        self.assertIn("ERROR     40060 Interaction has already been acknowledged", done.stdout)
        self.assertIn("ERROR     50035 Invalid Form Body: content: Must be 2000 or fewer in length", done.stdout)
        self.assertIn("bot log:", done.stdout)

    def test_expected_errors_pass_and_button_updates(self):
        done = run("/go", "expect error 40060", "expect error 50035", "click More", "expect clicked")
        self.assertEqual(done.returncode, 0, done.stdout)

    def test_late_answer(self):
        done = run("/slow", "expect no-answer", "expect error 10062")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("NO ANSWER within 3 s", done.stdout)

    def test_unanswered_click(self):
        done = run("/go", "expect error", "click Broken")
        self.assertEqual(done.returncode, 1)
        self.assertIn('NO ANSWER within 3 s, the user sees "This interaction failed"', done.stdout)

    def test_steps_a_user_could_not_do(self):
        for step, text in (("/nothing", "has not registered 'nothing', registered: echo, form, go, pick, secret, slow"),
                           ("/echo wrong:1", "is not option:value, options: text"), ("click Nope", "no message shows 'Nope'"),
                           ("/pick what:red", "is not a choice of 'what': Red wine, Red bull, Tea with milk"),
                           ("submit a=b", "no form is open"), ("dance", "I do not know the step"), ('say "x', "No closing quotation"),
                           ("as Nobody", "there is no user 'Nobody'"), ("expect hello", "expected hello")):
            done = run(step)
            self.assertEqual(done.returncode, 1, step)
            self.assertIn(text, done.stdout, step)
        done = run("/form", "submit name=x")
        self.assertIn("must have 2 to 4000 characters", done.stdout)

    def test_choices(self):
        done = run("/pick what:tea", 'expect "echo t"', '/pick what:"Red bull"', 'expect "echo b"', "/pick what:r", 'expect "echo r"')
        self.assertEqual(done.returncode, 0, done.stdout)

    def test_hidden_command(self):
        done = run("as Ben", "/secret")
        self.assertIn("Ben does not see /secret, it needs ADMINISTRATOR", done.stdout)

    def test_message_content_intent(self):
        without = run("say hello", 'expect "read: nothing"', 'say "@bot hello"', 'expect "hello"')
        self.assertEqual(without.returncode, 0, without.stdout)
        self.assertIn("did not ask for MESSAGE_CONTENT", without.stdout)
        done = run("say hello", 'expect "read: hello"', env=["INTENTS=33281"])
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("MESSAGE_CONTENT is a privileged intent", done.stdout)
        blind = run("say hello", env=["INTENTS=1"])
        self.assertIn("did not ask for the GUILD_MESSAGES intent", blind.stdout)

    def test_refused_logins(self):
        self.assertIn("closed with 4014: the bot asks for a privileged intent", run(options=["--portal-intents", ""], env=["INTENTS=33281"]).stdout)
        self.assertIn("closed with 4013", run(env=["INTENTS=1073741824"]).stdout)
        self.assertIn("the bot stopped before it was online", run(options=["--bad-token"]).stdout)

    def test_steps_from_stdin_and_json(self):
        done = run(options=["--json"], stdin="/echo text:hi\nexpect echo\n")
        result = json.loads(done.stdout)
        self.assertTrue(result["ok"], done.stdout)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["bot_log"][0], "GET /users/@me 200")

    def test_no_machine_token_in_output(self):
        done = run("/echo text:x", options=["--show-log"])
        self.assertNotIn("fake-token", done.stdout)

    def test_restart(self):
        done = run("/go", "expect error", "restart", "click More", "expect clicked")
        self.assertEqual(done.returncode, 0, done.stdout)

    def test_usage(self):
        self.assertEqual(subprocess.run([sys.executable, FAKE, "run"], capture_output=True).returncode, 2)
        self.assertEqual(run(options=["--bot-permissions", "FLY"]).returncode, 2)
        self.assertEqual(run(options=["--portal-intents", "GUILDS"]).returncode, 2)
        missing = run(bot=("no-such-program",))
        self.assertEqual(missing.returncode, 1)
        self.assertIn("cannot start the bot", missing.stdout)
        silent = run(bot=(sys.executable, "-c", "import time; time.sleep(30)"), options=["--start-timeout", "0.5"])
        self.assertIn("It never called the API", silent.stdout)


class RealDiscordIsBlocked(unittest.TestCase):
    ENV = dict(os.environ, FAKE_DISCORD_API="http://127.0.0.1:1/api", FAKE_DISCORD_GATEWAY="ws://127.0.0.1:1")
    SHIM = os.path.join(os.path.dirname(FAKE), "fakediscord", "shim")

    def test_python(self):
        code = ("import socket\nfor host in ('discord.com', 'gateway.discord.gg', 'cdn.discordapp.com.', 'localhost', 'notdiscord.com'):\n"
                "    try: socket.getaddrinfo(host, 443); print('found')\n    except OSError as e: print('blocked' if 'fake Discord' in str(e) else 'found')")
        done = subprocess.run([sys.executable, "-c", code], env=dict(self.ENV, PYTHONPATH=self.SHIM), capture_output=True, text=True)
        self.assertEqual(done.stdout.split(), ["blocked"] * 3 + ["found"] * 2, done.stderr)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_node(self):
        code = ("const dns = require('node:dns');for (const host of ['discord.com', 'gateway.discord.gg', 'cdn.discordapp.com', 'localhost'])"
                "dns.lookup(host, (e) => console.log(e?.code === 'EFAKEDISCORD' ? 'blocked' : 'found'));"
                "require('node:https').get('https://discord.com/').on('error', (e) => console.log(e.message))")
        done = subprocess.run(["node", "--require", os.path.join(self.SHIM, "fake-discord.cjs"), "-e", code], env=self.ENV, capture_output=True, text=True)
        self.assertEqual(sorted(done.stdout.splitlines()), ["blocked"] * 3 + ["fake Discord: blocked a connection to the real discord.com", "found"], done.stderr)


class Multipart(unittest.TestCase):
    def test_payload_and_files(self):
        body = (b'--B\r\nContent-Disposition: form-data; name="payload_json"\r\nContent-Type: application/json\r\n\r\n{"content": "a;b"}\r\n'
                b'--B\r\nContent-Disposition: form-data; name="files[0]"; filename="a.txt"\r\n\r\nline\r\n\r\nend\r\n--B--\r\n')
        req = wire.Request("POST", "/api/v10/x?a=1", {"content-type": 'multipart/form-data; boundary="B"'}, body)
        self.assertEqual(req.json(), {"content": "a;b"})
        self.assertEqual((req.files[0]["filename"], req.files[0]["content"]), ("a.txt", b"line\r\n\r\nend"))
        self.assertEqual((req.path, req.query), ("/api/v10/x", {"a": "1"}))


if __name__ == "__main__":
    unittest.main()
