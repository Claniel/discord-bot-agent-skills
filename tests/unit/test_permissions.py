import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "shared"))
import permissions as P  # noqa: E402

G, OWNER, BOT, BEN = "900000000000000100", "900000000000000201", "900000000000000001", "900000000000000202"


def guild(everyone="VIEW_CHANNEL,SEND_MESSAGES", bot="", staff=""):
    return {"id": G, "owner_id": OWNER, "roles": [
        {"id": G, "name": "@everyone", "position": 0, "permissions": everyone},
        {"id": "900000000000000401", "name": "Bot", "position": 2, "permissions": bot},
        {"id": "900000000000000402", "name": "Staff", "position": 3, "permissions": staff},
        {"id": "900000000000000403", "name": "Fan", "position": 1, "permissions": "0"},
        {"id": "900000000000000404", "name": "Other bot", "position": 1, "permissions": "0", "managed": True}]}


def member(uid=BOT, *roles, **extra):
    return dict({"id": uid, "roles": list(roles)}, **extra)


BOT_ROLE, STAFF, FAN = "900000000000000401", "900000000000000402", "900000000000000403"


class Names(unittest.TestCase):
    def test_every_spelling(self):
        for text in ("MODERATE_MEMBERS", "ModerateMembers", "moderate_members", "Moderate Members", "Timeout Members", "timeout"):
            self.assertEqual(P.find_name(text), "MODERATE_MEMBERS")
        self.assertEqual(P.find_name("Manage Server"), "MANAGE_GUILD")

    def test_unknown_name_suggests(self):
        with self.assertRaisesRegex(ValueError, "did you mean BAN_MEMBERS"):
            P.find_name("BAN_MEMBER")

    def test_numbers_over_32_bits(self):
        self.assertEqual(P.parse(["MODERATE_MEMBERS", "2048"]), (1 << 40) | 2048)
        self.assertEqual(P.names((1 << 40) | 2048), ["SEND_MESSAGES", "MODERATE_MEMBERS"])
        self.assertEqual(P.parse("0x8"), 8)
        self.assertEqual(P.parse(None), 0)


class Compute(unittest.TestCase):
    def test_owner_and_admin(self):
        self.assertEqual(P.compute(guild(), member(OWNER)), P.ALL)
        channel = {"type": 0, "permission_overwrites": [{"id": G, "allow": "0", "deny": "VIEW_CHANNEL"}]}
        self.assertEqual(P.compute(guild(bot="ADMINISTRATOR"), member(BOT, BOT_ROLE), channel), P.ALL)

    def test_allow_of_one_role_beats_deny_of_another(self):
        channel = {"type": 0, "permission_overwrites": [{"id": STAFF, "allow": "0", "deny": "SEND_MESSAGES"}, {"id": BOT_ROLE, "allow": "SEND_MESSAGES", "deny": "0"}]}
        self.assertTrue(P.compute(guild(), member(BOT, BOT_ROLE, STAFF), channel) & P.BITS["SEND_MESSAGES"])

    def test_member_overwrite_is_last(self):
        channel = {"type": 0, "permission_overwrites": [{"id": BOT_ROLE, "allow": "SEND_MESSAGES", "deny": "0"}, {"id": BOT, "allow": "0", "deny": "SEND_MESSAGES"}]}
        self.assertFalse(P.compute(guild(), member(BOT, BOT_ROLE), channel) & P.BITS["SEND_MESSAGES"])

    def test_hidden_channel_keeps_only_server_permissions(self):
        channel = {"type": 0, "permission_overwrites": [{"id": G, "allow": "0", "deny": "VIEW_CHANNEL"}]}
        self.assertEqual(P.names(P.compute(guild(bot="KICK_MEMBERS,EMBED_LINKS"), member(BOT, BOT_ROLE), channel)), ["KICK_MEMBERS"])

    def test_thread_and_timeout(self):
        thread = {"type": 11, "permission_overwrites": []}
        self.assertFalse(P.compute(guild(), member(), thread) & P.BITS["SEND_MESSAGES"])
        self.assertTrue(P.compute(guild(everyone="VIEW_CHANNEL,SEND_MESSAGES_IN_THREADS"), member(), thread) & P.BITS["SEND_MESSAGES"])
        out = member(BEN, communication_disabled_until="2100-01-01T00:00:00Z")
        self.assertEqual(P.names(P.compute(guild(), out)), ["VIEW_CHANNEL"])
        over = member(BEN, communication_disabled_until="2020-01-01T00:00:00Z")
        self.assertEqual(P.names(P.compute(guild(), over)), ["VIEW_CHANNEL", "SEND_MESSAGES"])


class Hierarchy(unittest.TestCase):
    def can(self, action, target=None, role=None, bot="BAN_MEMBERS,MANAGE_ROLES,MODERATE_MEMBERS", staff=""):
        return P.hierarchy(guild(bot=bot, staff=staff), member(BOT, BOT_ROLE), action, target, role)

    def test_order(self):
        self.assertTrue(self.can("ban", member(BEN, FAN))[0])
        self.assertIn("not below the highest role", self.can("ban", member(BEN, STAFF))[1])
        self.assertIn("not below the highest role", self.can("ban", member(BEN, STAFF), bot="ADMINISTRATOR")[1])
        self.assertIn("owner", self.can("ban", member(OWNER))[1])
        self.assertIn("needs KICK_MEMBERS", self.can("kick", member(BEN))[1])

    def test_roles(self):
        self.assertTrue(self.can("give-role", role=FAN)[0])
        self.assertIn("belongs to an integration", self.can("give-role", role="900000000000000404")[1])
        self.assertFalse(self.can("give-role", role=BOT_ROLE)[0])


class CommandLine(unittest.TestCase):
    EXAMPLE = os.path.join(ROOT, "skills", "discord-permissions", "assets", "example.json")

    def run_tool(self, *args, stdin=""):
        return subprocess.run([sys.executable, os.path.join(ROOT, "shared", "permissions.py"), *args], input=stdin, capture_output=True, text=True)

    def test_why_is_the_text_in_the_skill(self):
        done = self.run_tool("why", self.EXAMPLE, "SEND_MESSAGES")
        self.assertEqual(done.returncode, 1)
        with open(os.path.join(ROOT, "skills", "discord-permissions", "SKILL.md"), encoding="utf-8") as fh:
            self.assertIn(done.stdout.strip(), fh.read())

    def test_can(self):
        done = self.run_tool("can", self.EXAMPLE, "ban")
        self.assertEqual(done.returncode, 1)
        self.assertIn("NOT allowed", done.stdout)

    def test_invite(self):
        done = self.run_tool("invite", "123456789012345678", "BAN_MEMBERS", "--guild", G)
        self.assertEqual(done.stdout.strip(), "https://discord.com/oauth2/authorize?client_id=123456789012345678&permissions=4&integration_type=0"
                         f"&scope=bot+applications.commands&guild_id={G}&disable_guild_select=true")
        self.assertIn("warning", self.run_tool("invite", "123456789012345678", "8").stderr)
        self.assertEqual(self.run_tool("invite", "my-bot").returncode, 2)

    def test_bad_input(self):
        self.assertEqual(self.run_tool("why", "-", "SEND_MESSAGES", stdin=json.dumps({"guild": {}})).returncode, 2)
        self.assertEqual(self.run_tool("number", "FLY").returncode, 2)


if __name__ == "__main__":
    unittest.main()
