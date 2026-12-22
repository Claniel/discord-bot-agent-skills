import copy
import json
import os
import random
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "shared"))
import check_payload  # noqa: E402

FIXTURES = os.path.join(ROOT, "tests", "fixtures", "payloads")


def load(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return json.load(fh)


def grow(node):
    """"@300" in a fixture means a text with 300 characters."""
    if isinstance(node, str) and node[:1] == "@" and node[1:].isdigit():
        return "x" * int(node[1:])
    if isinstance(node, dict):
        return {k: grow(v) for k, v in node.items()}
    return [grow(v) for v in node] if isinstance(node, list) else node


def places(node, path=()):
    yield path
    for key, value in node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ():
        yield from places(value, path + (key,))


class Payloads(unittest.TestCase):
    def test_good(self):
        for name, (kind, payload) in load("good.json").items():
            errors = [p.as_dict() for p in check_payload.check(kind, payload) if p.level == "error"]
            self.assertEqual(errors, [], name)

    def test_bad(self):
        for name, (kind, payload, expected) in load("bad.json").items():
            found = [(check_payload.dotted(p.path), p.message) for p in check_payload.check(kind, grow(payload)) if p.level == "error"]
            self.assertEqual([p for p, _m in found], [p for p, _t in expected], name)
            for (_path, message), (_p, text) in zip(found, expected):
                self.assertIn(text.lower(), message.lower(), name)

    def test_limits_are_exact(self):
        self.assertEqual(check_payload.check("message", {"content": "x" * 2000}), [])
        self.assertEqual(len(check_payload.check("message", {"content": "x" * 2001})), 1)

    def test_never_crashes(self):
        """Every value of every good payload replaced by something wrong."""
        rng = random.Random(1)
        junk = [None, 0, -1, 3.5, True, "", "x", [], {}, [1], ["a"], [[]], {"a": 1}, {"type": 99}, {"type": []}, "9" * 50, float("nan")]
        for kind, payload in load("good.json").values():
            for path in places(payload):
                for value in rng.sample(junk, 6):
                    broken = copy.deepcopy(payload)
                    if path:
                        node = broken
                        for key in path[:-1]:
                            node = node[key]
                        node[path[-1]] = copy.deepcopy(value)
                    else:
                        broken = value
                    for p in check_payload.check(kind, broken):
                        json.dumps(p.as_dict())
                    check_payload.guess(broken)

    def test_guess(self):
        for kind, payload in load("good.json").values():
            self.assertEqual(check_payload.guess(payload), "message" if kind == "edit" else kind)


class CommandLine(unittest.TestCase):
    def run_tool(self, *args, stdin=""):
        return subprocess.run([sys.executable, os.path.join(ROOT, "shared", "check_payload.py"), *args], input=stdin, capture_output=True, text=True)

    def test_exit_codes(self):
        self.assertEqual(self.run_tool("auto", "-", stdin='{"content": "hi"}').returncode, 0)
        bad = self.run_tool("auto", "-", "--json", stdin='{"content": ""}')
        self.assertEqual(bad.returncode, 1)
        self.assertTrue(json.loads(bad.stdout))
        self.assertEqual(self.run_tool("auto", "-", stdin="{").returncode, 2)
        self.assertEqual(self.run_tool("message", "/no/such/file").returncode, 2)


if __name__ == "__main__":
    unittest.main()
