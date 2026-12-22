"""The generated data and the tool that generates it."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import refresh_data  # noqa: E402


def load(name):
    with open(os.path.join(ROOT, "shared", name), encoding="utf-8") as fh:
        return json.load(fh)


class Data(unittest.TestCase):
    def test_source_is_named(self):
        for name in ("limits.json", "permissions.json", "intents.json", "errors.json"):
            source = load(name)["source"]
            self.assertRegex(source["commit"], "^[0-9a-f]{40}$")
            self.assertEqual(source["license"], "CC BY-SA 4.0")

    def test_well_known_values(self):
        limits = load("limits.json")["limits"]
        self.assertEqual((limits["message.content"], limits["select.options"], limits["interaction.first_answer_seconds"]), (2000, 25, 3))
        bits = {p["name"]: p["bit"] for p in load("permissions.json")["permissions"]}
        self.assertEqual((bits["ADMINISTRATOR"], bits["MODERATE_MEMBERS"]), (3, 40))
        self.assertEqual(len(set(bits.values())), len(bits))
        intents = {i["name"]: i for i in load("intents.json")["intents"]}
        self.assertEqual(sorted(n for n, i in intents.items() if i.get("privileged")), ["GUILD_MEMBERS", "GUILD_PRESENCES", "MESSAGE_CONTENT"])
        errors = load("errors.json")
        self.assertIn("Unknown interaction", errors["json"]["10062"])
        self.assertFalse(errors["gateway_close"]["4014"]["reconnect"])


class Parser(unittest.TestCase):
    TEXT = "# Page\n\n## Things\n\n| Field | Value |\n|---|---|\n| [`name`](/x) | text, max 12 characters |\n| other | 5 |\n\n## More\n\n| Field | Value |\n|---|---|\n| name | no |\n"

    def test_table(self):
        rows = refresh_data.table(self.TEXT, "Things")
        self.assertEqual(len(rows), 2)

    def test_missing_heading_is_named(self):
        with self.assertRaisesRegex(refresh_data.DocsChanged, "Nothing Here"):
            refresh_data.section(self.TEXT, "Nothing Here")

    def test_differences(self):
        self.assertEqual(list(refresh_data.differences({"a": 1}, {"a": 1})), [])
        self.assertEqual(len(list(refresh_data.differences({"a": 1, "b": 2}, {"a": 2}))), 2)


if __name__ == "__main__":
    unittest.main()
