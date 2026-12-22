import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SETUP = os.path.join(ROOT, "skills", "discord-bot-setup")
sys.path.insert(0, os.path.join(SETUP, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "skills", "discord-voice", "scripts"))
import check_bot_project  # noqa: E402
import voice_check  # noqa: E402

FAKE_TOKEN = "M" + "a" * 24 + "." + "b" * 6 + "." + "c" * 30       # put together here, so that no scanner takes it for a real one


class Project(unittest.TestCase):
    def check(self, files, git=False):
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in files.items():
                path = os.path.join(tmp, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text)
            if git:
                subprocess.run(["git", "init", "-q", tmp], check=True)
                if git == "tracked":
                    subprocess.run(["git", "-C", tmp, "add", "-f", ".env"], check=True)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = check_bot_project.main([tmp, "--json"])
        self.assertNotIn("ccc", out.getvalue())
        return code, json.loads(out.getvalue())["items"] if code != 2 else out.getvalue()

    def problems(self, files, **kwargs):
        return [f"{i['where']} {i['text']}" for i in self.check(files, **kwargs)[1] if i["level"] == "problem"]

    PACKAGE = '{"dependencies": {"discord.js": "^14.28.1"}}'

    def test_templates_are_clean(self):
        for name in ("discord-js", "discord-py"):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(check_bot_project.main([os.path.join(SETUP, "assets", name)]), 0)
            self.assertIn("0 problems, 0 notes", out.getvalue())

    def test_token_in_code(self):
        found = self.problems({"package.json": self.PACKAGE, "a.js": f"\nclient.login('{FAKE_TOKEN}')\n"})
        self.assertEqual(found, ["a.js:2 this looks like a bot token in a normal file"])

    def test_env_file(self):
        files = {"package.json": self.PACKAGE, ".env": "DISCORD_TOKEN=x"}
        self.assertEqual(self.problems(files, git=True), [".env nothing stops git from committing this file"])
        self.assertEqual(self.problems(dict(files, **{".gitignore": ".env\n"}), git=True), [])
        self.assertIn("git tracks this file", self.problems(files, git="tracked")[0])

    def test_javascript_intents(self):
        code = "const c = new Client({ intents: [GatewayIntentBits.Guilds] });\nc.on(Events.MessageCreate, (m) => m.content);\nc.on('guildMemberAdd', x);"
        found = self.problems({"package.json": self.PACKAGE, "a.js": code})
        self.assertEqual([f.split(" needs the ")[1].split(" ")[0] for f in found], ["GUILD_MESSAGES", "GUILD_MEMBERS", "MESSAGE_CONTENT"])
        self.assertTrue(found[0].startswith("a.js:2"))

    def test_python_intents(self):
        base = "import discord\nintents = discord.Intents.default()\n{}@client.event\nasync def on_message(message):\n    print(message.content)\n"
        files = {"requirements.txt": "discord.py>=2.7\n"}
        self.assertEqual(len(self.problems(dict(files, **{"bot.py": base.format("")}))), 1)
        self.assertEqual(self.problems(dict(files, **{"bot.py": base.format("intents.message_content = True\n")})), [])
        prefix = "import discord\nfrom discord.ext import commands\nintents = discord.Intents.default()\nbot = commands.Bot(command_prefix='!', intents=intents)\n@bot.command()\nasync def a(ctx): ...\n"
        self.assertIn("MESSAGE_CONTENT", self.problems(dict(files, **{"bot.py": prefix}))[0])

    def test_old_versions_and_names(self):
        self.assertIn("is too old", self.problems({"package.json": '{"dependencies": {"discord.js": "13.6.0", "@discordjs/voice": "^0.16.0"}}'})[0])
        found = self.problems({"requirements.txt": "discord.py==1.7.3", "discord.py": "", "b.py": "import discord, time\ntime.sleep(5)\n"})
        self.assertEqual(len(found), 3)

    def test_comments_do_not_count(self):
        code = "// new MessageEmbed() was the old name\nnew Client({ intents: [GatewayIntentBits.Guilds] });"
        self.assertEqual(self.check({"package.json": self.PACKAGE, "a.js": code})[1], [])

    def test_not_a_bot(self):
        self.assertEqual(self.check({"a.js": "1"})[0], 2)


class Voice(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(voice_check.numbers("0.19.2"), (0, 19, 2))
        self.assertLess(voice_check.numbers("0.18.0"), voice_check.VOICE_MIN)
        self.assertGreaterEqual(voice_check.numbers("2.7.1"), voice_check.PY_MIN)

    def test_folder_without_bot(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(voice_check.main([tmp]), 2)

    def test_missing_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "requirements.txt"), "w", encoding="utf-8") as fh:
                fh.write("discord.py[voice]\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = voice_check.main([tmp, "--python", os.path.join(tmp, "nothing")])
        self.assertEqual(code, 1)
        self.assertIn("Not ready for voice.", out.getvalue())


class Repository(unittest.TestCase):
    def tool(self, *args):
        return subprocess.run([sys.executable, *(os.path.join(ROOT, a) if "/" in a else a for a in args)], capture_output=True, text=True)

    def test_copies_are_equal(self):
        done = self.tool("tools/sync_shared.py", "--check")
        self.assertEqual(done.returncode, 0, done.stdout)

    def test_lint(self):
        done = self.tool("tools/lint_skills.py")
        self.assertEqual(done.returncode, 0, done.stdout)


if __name__ == "__main__":
    unittest.main()
