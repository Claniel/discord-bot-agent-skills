"""Starts a bot against the fake Discord, plays the user and prints what the bot did."""
import asyncio
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

from . import check_payload, permissions
from .server import APP_ID, FIRST_ANSWER, GENERAL_ID, GUILD_ID, OWNER_ID, walk_components

SHIM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shim")
TOKEN = "fake-token.not-a-real-token.for-local-tests"
TOKEN_NAMES = ("DISCORD_TOKEN", "DISCORD_BOT_TOKEN", "BOT_TOKEN", "TOKEN")
APP_NAMES = ("DISCORD_CLIENT_ID", "CLIENT_ID", "CLIENTID", "BOT_ID", "DISCORD_APPLICATION_ID", "APPLICATION_ID", "DISCORD_APP_ID", "APP_ID")
GUILD_NAMES = ("DISCORD_GUILD_ID", "GUILD_ID", "GUILDID", "TEST_GUILD_ID", "DEV_GUILD_ID")
SELECT_TYPES = {5: "users", 6: "roles", 7: "mentionables", 8: "channels"}
EXPLAIN = {
    4004: "the token was refused",
    4013: "the intents number is not valid",
    4014: "the bot asks for a privileged intent that is off in the Developer Portal",
}


class StepError(Exception):
    """A step cannot be done, or an expectation is not met."""


def bot_env(server, extra=()):
    """Environment that sends an unchanged bot to the fake."""
    env = dict(os.environ)
    env.update({n: TOKEN for n in TOKEN_NAMES}, **{n: APP_ID for n in APP_NAMES}, **{n: GUILD_ID for n in GUILD_NAMES})
    env.update(FAKE_DISCORD_API=server.api_url, FAKE_DISCORD_GATEWAY=server.gateway_url, PYTHONUNBUFFERED="1", NO_COLOR="1",
               PYTHONPATH=os.pathsep.join(filter(None, [SHIM, env.get("PYTHONPATH")])),
               NODE_OPTIONS=f"{env.get('NODE_OPTIONS', '')} --require \"{os.path.join(SHIM, 'fake-discord.cjs').replace(os.sep, '/')}\"".strip())
    env.pop("FORCE_COLOR", None)
    for item in extra:
        name, _, value = item.partition("=")
        env[name] = value.format(token=TOKEN, app_id=APP_ID, guild_id=GUILD_ID, api=server.api_url, gateway=server.gateway_url)
    return env


def quoted(text, limit=300):
    text = " / ".join(line.strip() for line in str(text).splitlines() if line.strip())
    return f'"{text[:limit]}{"..." if len(text) > limit else ""}"'


def describe_component(comp):
    kind = comp["type"]
    if kind == 2:
        name = comp.get("label") or (comp.get("emoji") or {}).get("name") or "?"
        return f"[{name}]" + (" (disabled)" if comp.get("disabled") else "")
    if kind == 26:
        return f"[{comp.get('label')}]"
    if kind == 3:
        return f"[select {comp.get('placeholder') or comp['custom_id']}: {', '.join(o['label'] for o in comp.get('options', []))}]"
    if kind in SELECT_TYPES:
        return f"[select {comp.get('placeholder') or SELECT_TYPES[kind]}]"
    if kind == 10:
        return quoted(comp["content"])
    if kind == 12:
        return f"({len(comp['items'])} pictures or videos)"
    return ""


def describe_message(msg):
    parts = []
    if msg["content"]:
        parts.append(quoted(msg["content"]))
    for e in msg["embeds"]:
        bits = [quoted(e[k]) for k in ("title", "description") if e.get(k)]
        bits += [f"{f['name']}: {quoted(f['value'], 80)}" for f in e.get("fields", [])]
        parts.append("embed " + " ".join(bits))
    parts += [d for d in map(describe_component, walk_components(msg["components"])) if d]
    parts += [f"file {a['filename']} ({a['size']} bytes)" for a in msg["attachments"]]
    return " ".join(parts) or "(empty message)"


def inputs_of(modal):
    """(label, component) of every input in a modal, new style (Label) and old style (action row)."""
    for comp in modal.get("components", []):
        if comp["type"] == 18:
            yield comp.get("label", ""), comp["component"]
        elif comp["type"] == 1:
            for child in comp["components"]:
                yield child.get("label", ""), child


def describe_modal(modal):
    fields = [f"{label or c['custom_id']}{'' if c.get('required', True) else ' (optional)'}" for label, c in inputs_of(modal)]
    return f"opens the form {quoted(modal['title'])} with {', '.join(fields) or 'no inputs'}"


def text_of(msg):
    """All text of a message a user can read, for expectations."""
    out = [msg["content"]]
    for e in msg["embeds"]:
        out += [e.get("title") or "", e.get("description") or "", (e.get("footer") or {}).get("text") or "", (e.get("author") or {}).get("name") or ""]
        for f in e.get("fields", []):
            out += [f["name"], f["value"]]
    for c in walk_components(msg["components"]):
        out += [str(c.get(k) or "") for k in ("content", "label", "placeholder")] + [o["label"] for o in c.get("options") or []]
    out += [a["filename"] for a in msg["attachments"]]
    return "\n".join(filter(None, out))


class Runner:
    """Plays one user after another. `out` gets the transcript lines."""

    def __init__(self, server, command, env=(), cwd=None, before=None, out=print, start_timeout=30.0, answer_timeout=20.0):
        self.server, self.command, self.extra_env, self.cwd = server, command, list(env), cwd
        self.before, self.out, self.start_timeout, self.answer_timeout = before, out, start_timeout, answer_timeout
        self.process = None
        self.lines = []                 # what the bot printed
        self.reader = None
        self.user, self.channel = OWNER_ID, GENERAL_ID
        self.shown = self.mark = 0      # events printed so far, start of the newest action
        self.last = None                # newest interaction
        self.modal = None               # open form: (interaction, modal, message)
        self.steps = self.checks = 0
        self.no_answer = False
        self.problems = []              # API errors and missing answers that no "expect" asked for

    # bot process ---------------------------------------------------------------
    async def spawn(self, command):
        kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        shell = isinstance(command, str)
        start = asyncio.create_subprocess_shell if shell else asyncio.create_subprocess_exec
        args = [command] if shell else [shutil.which(command[0]) or command[0], *command[1:]]     # npm is npm.cmd on Windows
        try:
            process = await start(*args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.cwd,
                                  env=bot_env(self.server, self.extra_env), limit=2 ** 20, **kwargs)
        except (FileNotFoundError, PermissionError, NotADirectoryError) as exc:
            raise StepError(f"cannot start the bot: {exc}") from None

        async def read():
            async for raw in process.stdout:
                self.lines.append(re.sub(r"\x1b\[[0-9;]*m", "", raw.decode("utf-8", "replace")).rstrip())
        return process, asyncio.ensure_future(read())

    async def start(self):
        if self.before:
            process, reader = await self.spawn(self.before)
            code = await asyncio.wait_for(process.wait(), 60)
            await reader
            self.flush()
            if code:
                raise StepError(f"'{self.before}' ended with exit code {code}")
        await self.start_bot()

    async def start_bot(self):
        began = time.monotonic()
        seen = len(self.server.events)
        self.process, self.reader = await self.spawn(self.command)

        def state():
            for e in self.server.events[seen:]:
                if e["kind"] == "refused" or e["kind"] == "online" and e["home"]:     # home: the shard of the test server
                    return e
            return self.process.returncode is not None or None
        found = await self.until(state, self.start_timeout)
        if found is True:
            await asyncio.wait([self.reader], timeout=2)
            raise StepError(f"the bot stopped before it was online, exit code {self.process.returncode}")
        if not found:
            hint = "" if self.server.library else ". It never called the API: is this a discord.js or discord.py bot, and does it start by itself?"
            raise StepError(f"the bot was not online after {self.start_timeout:.0f} s{hint}")
        if found["kind"] == "refused":
            await self.until(lambda: self.process.returncode is not None, 3)
            raise StepError(f"gateway closed with {found['code']}: {EXPLAIN[found['code']]}"
                            + (f" ({', '.join(found['intents'])})" if found.get("intents") else ""))
        shard = f", shard {found['shard'][0]} of {found['shard'][1]} has the test server" if found["shard"][1] > 1 else ""
        self.out(f"online    {self.server.library or 'bot'} after {time.monotonic() - began:.1f} s{shard}, "
                 f"intents: {', '.join(found['intents']) or 'none'}")
        for name in found["privileged"]:
            self.out(f"note      {name} is a privileged intent, it must be on in the Developer Portal (Bot page)")
        if "GUILDS" not in found["intents"]:
            self.out("note      without the GUILDS intent the bot knows no servers, channels or roles")
        await self.quiet(0.4)
        self.flush()

    async def stop_bot(self):
        if not self.process or self.process.returncode is not None:
            return self.process and self.process.returncode
        try:
            if os.name == "nt":     # no SIGTERM there, end the whole tree
                await asyncio.create_subprocess_exec("taskkill", "/T", "/F", "/PID", str(self.process.pid), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                os.killpg(self.process.pid, signal.SIGTERM)
            await asyncio.wait_for(self.process.wait(), 5)
        except asyncio.TimeoutError:
            self.out("note      the bot did not stop within 5 s after SIGTERM, killed it")
            self.process.kill() if os.name == "nt" else os.killpg(self.process.pid, signal.SIGKILL)
            await self.process.wait()
        except ProcessLookupError:
            pass
        await asyncio.wait([self.reader], timeout=2)
        return self.process.returncode

    # waiting -------------------------------------------------------------------
    async def until(self, test, timeout):
        """Wait until test() is truthy. Returns its value, or None after the timeout."""
        end = time.monotonic() + timeout
        while True:
            value = test()
            if value:
                return value
            left = end - time.monotonic()
            if left <= 0:
                return None
            self.server.changed.clear()
            try:
                await asyncio.wait_for(self.server.changed.wait(), min(left, 0.1))
            except asyncio.TimeoutError:
                pass

    async def quiet(self, seconds):
        """Wait until nothing new happened for a moment."""
        count = -1
        while count != len(self.server.events):
            count = len(self.server.events)
            await asyncio.sleep(seconds)

    async def settle(self, inter):
        """Wait for the answer to an interaction, including a deferred one."""
        self.no_answer = False
        await self.until(lambda: inter.answered or self.dead(), FIRST_ANSWER + 0.05)
        if not inter.answered:
            self.no_answer = True
            self.problems.append("no answer within 3 s")
            self.flush()
            seen = {3: "\"This interaction failed\"", 4: "no suggestions", 5: "an error in the form"}.get(self.last.payload["type"], "\"The application did not respond\"")
            self.out(f"bot       NO ANSWER within 3 s, the user sees {seen}")
            await self.until(lambda: any(e["kind"] == "error" for e in self.server.events[self.mark:]) or self.dead(), 2)
        elif inter.waiting:
            self.flush()
            await self.until(lambda: not inter.waiting or self.dead(), self.answer_timeout if inter.answered == 5 else 1)
            if inter.waiting and inter.answered == 5:
                self.no_answer = True
                self.problems.append("a deferred reply was never edited")
                self.out(f"bot       deferred but never edited the reply within {self.answer_timeout:.0f} s, the user still sees \"thinking...\"")
        await self.quiet(0.12)
        if inter.modal:
            self.modal = (inter, inter.modal, inter.payload.get("message"))
        self.flush()

    def dead(self):
        return self.process.returncode is not None

    # transcript ----------------------------------------------------------------
    def flush(self):
        events, self.shown = self.server.events[self.shown:], len(self.server.events)
        for e in events:
            kind, inter = e["kind"], e.get("interaction")
            took = f"{(e['at'] - inter.created) * 1000:.0f} ms" if inter else ""
            private = " (only visible to the user)" if e.get("message") and e["message"]["flags"] & 64 else ""
            if kind == "commands":
                self.out(f"commands  {' '.join(e['names'])} ({e['scope']})")
            elif kind in ("reply", "follow-up", "message", "update", "edit"):
                verb = {"reply": "answers", "follow-up": "follows up", "message": "writes", "update": "updates the message",
                        "edit": "edits the message"}[kind]
                where = "" if inter or e["message"]["channel_id"] == GENERAL_ID else f" in {self.server.channels[e['message']['channel_id']]['name']}"
                self.out(f"bot       {verb}{where}{f' after {took}' if took else ''}{private}: {describe_message(e['message'])}")
            elif kind == "defer":
                self.out(f"bot       defers after {took}{' (only visible to the user)' if e['data'].get('flags', 0) & 64 else ''}")
            elif kind == "modal":
                self.out(f"bot       {describe_modal(e['data'])}")
            elif kind == "choices":
                self.out(f"bot       suggests {', '.join(c['name'] for c in e['data'].get('choices', [])) or 'nothing'}")
            elif kind == "error":
                self.problems.append(f"API error {e['code']} {e['text']}")
                self.out(f"ERROR     {e['code']} {e['text']}{': ' + e['detail'] if e['detail'] else ''}")
            elif kind == "action":
                self.out(f"bot       {e['text']}")
            elif kind == "delete":
                self.out("bot       deletes a message")
            elif kind == "voice":
                self.out("note      the bot wants to join a voice channel, the fake Discord has no voice server")

    # user actions --------------------------------------------------------------
    def visible_messages(self):
        """Newest first, the messages the acting user can see in this channel."""
        for msg in reversed(list(self.server.messages.get(self.channel, {}).values())):
            if not msg["flags"] & 64 or (msg.get("interaction_metadata") or {}).get("user", {}).get("id") == self.user:
                yield msg

    def person(self, text):
        name = text.lstrip("@").lower()
        for uid, user in self.server.users.items():
            if name in (uid, (user["global_name"] or "").lower(), user["username"].lower()):
                return uid
        raise StepError(f"there is no user '{text}', known: {', '.join(self.server.name(u) for u in self.server.members)}")

    def lookup(self, text, table, what):
        name = text.lstrip("#@").lower()
        for key, item in table.items():
            if name in (key, item["name"].lower()):
                return key
        raise StepError(f"there is no {what} '{text}', known: {', '.join(i['name'] for i in table.values())}")

    def resolve(self, kind, text, resolved):
        """Turn typed text into the value Discord sends, and fill the resolved part."""
        s = self.server
        if kind == 4:
            return self.number(text, int)
        if kind == 10:
            return self.number(text, float)
        if kind == 5:
            if text.lower() not in ("true", "false"):
                raise StepError(f"'{text}' is not true or false")
            return text.lower() == "true"
        if kind == 9:
            kind = 6 if any(text.lstrip("@").lower() in ((u["global_name"] or "").lower(), u["username"].lower()) for u in s.users.values()) else 8
        if kind == 6:
            uid = self.person(text)
            resolved.setdefault("users", {})[uid] = s.users[uid]
            if uid in s.members:
                member = s.member_payload(uid, self.channel)
                resolved.setdefault("members", {})[uid] = {k: v for k, v in member.items() if k not in ("user", "deaf", "mute")}
            return uid
        if kind == 7:
            cid = self.lookup(text, s.channels, "channel")
            resolved.setdefault("channels", {})[cid] = dict(s.channels[cid], permissions=str(s.compute(self.user, cid)))
            return cid
        if kind == 8:
            rid = self.lookup(text, s.roles, "role")
            resolved.setdefault("roles", {})[rid] = s.roles[rid]
            return rid
        if kind in (11, 19):
            aid = s.new_id()
            url = f"https://cdn.discordapp.com/ephemeral-attachments/{aid}/{text}"
            resolved.setdefault("attachments", {})[aid] = {"id": aid, "filename": text, "size": 1024, "url": url, "proxy_url": url,
                                                          "ephemeral": True, "content_type": "application/octet-stream"}
            return aid
        return text

    @staticmethod
    def number(text, kind):
        try:
            return kind(text)
        except ValueError:
            raise StepError(f"'{text}' is not a number, Discord does not let the user send that") from None

    def find_command(self, name, kind=1):
        stores = list(self.server.commands.values())
        for store in stores:
            for cmd in store.values():
                if cmd["name"] == name and cmd["type"] == kind:
                    need = cmd.get("default_member_permissions")
                    have = self.server.compute(self.user, self.channel)
                    if need is not None and not have & permissions.BITS["ADMINISTRATOR"] and (int(need) & ~have or int(need) == 0):
                        raise StepError(f"{self.server.name(self.user)} does not see /{name}, it needs {', '.join(permissions.names(int(need))) or 'admin'}")
                    return cmd
        known = sorted(c["name"] for s in stores for c in s.values())
        raise StepError(f"the bot has not registered '{name}'" + (f", registered: {', '.join(known)}" if known else ", it has registered no commands at all"))

    def build_options(self, words, options, resolved, typing=False):
        subs = {o["name"]: o for o in options if o["type"] in (1, 2)}
        if subs:
            if not words or words[0] not in subs:
                raise StepError(f"pick a subcommand: {', '.join(subs)}")
            sub = subs[words[0]]
            return [{"name": sub["name"], "type": sub["type"], "options": self.build_options(words[1:], sub.get("options") or [], resolved, typing)}]
        known, out = {o["name"]: o for o in options}, []
        for i, word in enumerate(words):
            name, sep, text = word.partition(":")
            if not sep or name not in known:
                raise StepError(f"'{word}' is not option:value, options: {', '.join(known) or 'none'}")
            opt = known[name]
            focused = typing and i == len(words) - 1
            if focused and not opt.get("autocomplete"):
                raise StepError(f"option '{name}' has no autocomplete")
            choices = {str(key): c["value"] for c in opt.get("choices") or [] for key in (c["value"], c["name"])}
            if focused:
                value = text
            elif choices:
                starts = [c["name"] for c in opt["choices"] if text and c["name"].lower().startswith(text.lower())]
                if text not in choices and len(starts) == 1:     # the start of a long name is enough
                    text = starts[0]
                if text not in choices:
                    raise StepError(f"'{text}' is not a choice of '{name}': {', '.join(c['name'] for c in opt['choices'])}")
                value = choices[text]
            else:
                value = self.resolve(opt["type"], text, resolved)
                self.check_option(opt, value)
            out.append(dict({"name": name, "type": opt["type"], "value": value}, **({"focused": True} if focused else {})))
        missing = [o["name"] for o in options if o.get("required") and o["name"] not in {x["name"] for x in out}]
        if missing and not typing:
            raise StepError(f"required option missing: {', '.join(missing)}. Discord does not let the user send that")
        return out

    @staticmethod
    def check_option(opt, value):
        size = len(value) if opt["type"] == 3 else value
        low, high = (opt.get("min_length"), opt.get("max_length")) if opt["type"] == 3 else (opt.get("min_value"), opt.get("max_value"))
        if opt["type"] in (3, 4, 10) and ((low is not None and size < low) or (high is not None and size > high)):
            raise StepError(f"'{opt['name']}' must be {low if low is not None else 'any'} to {high if high is not None else 'any'}, Discord does not let the user send {value!r}")

    async def slash(self, words, typing=False):
        cmd = self.find_command(words[0].lstrip("/"))
        resolved = {}
        data = {"id": cmd["id"], "name": cmd["name"], "type": 1, "options": self.build_options(words[1:], cmd.get("options") or [], resolved, typing)}
        if resolved:
            data["resolved"] = resolved
        if cmd.get("guild_id"):
            data["guild_id"] = cmd["guild_id"]
        await self.send(4 if typing else 2, data)

    async def send(self, kind, data, message=None):
        self.modal = None
        self.last = await self.server.interact(self.user, self.channel, kind, data, message)
        await self.settle(self.last)

    async def context(self, words):
        if len(words) < 2 or words[0] not in ("user", "message"):
            raise StepError("write: menu user \"Command name\" Ben, or: menu message \"Command name\"")
        cmd = self.find_command(words[1], 2 if words[0] == "user" else 3)
        resolved, data = {}, {"id": cmd["id"], "name": cmd["name"], "type": cmd["type"]}
        if words[0] == "user":
            data["target_id"] = self.resolve(6, words[2] if len(words) > 2 else "Ben", resolved)
        else:
            msg = next(self.visible_messages(), None)
            if not msg:
                raise StepError("there is no message yet, use: say \"text\" first")
            data["target_id"], resolved["messages"] = msg["id"], {msg["id"]: msg}
        await self.send(2, dict(data, resolved=resolved))

    def find_component(self, text, kinds):
        seen = []
        for msg in self.visible_messages():
            for comp in walk_components(msg["components"]):
                if comp["type"] not in kinds:
                    continue
                names = [comp.get("custom_id"), comp.get("label"), comp.get("placeholder"), (comp.get("emoji") or {}).get("name")]
                if text in names:
                    if comp.get("disabled"):
                        raise StepError(f"'{text}' is disabled")
                    if comp.get("url"):
                        raise StepError(f"'{text}' is a link to {comp['url']}, the bot does not hear about the click")
                    return msg, comp
                seen.append(comp.get("label") or comp.get("placeholder") or comp.get("custom_id"))
        raise StepError(f"no message shows '{text}'" + (f", there is: {', '.join(map(str, seen))}" if seen else ""))

    async def click(self, words):
        msg, comp = self.find_component(" ".join(words), (2, 26))
        await self.send(3, {"custom_id": comp["custom_id"], "component_type": comp["type"], "id": comp["id"]}, msg)

    async def select(self, words):
        msg, comp = self.find_component(words[0], (3, 5, 6, 7, 8))
        resolved = {}
        values = self.pick(comp, words[1:], resolved)
        data = {"custom_id": comp["custom_id"], "component_type": comp["type"], "id": comp["id"], "values": values}
        await self.send(3, dict(data, **({"resolved": resolved} if resolved else {})), msg)

    def pick(self, comp, words, resolved):
        if comp.get("options"):
            table = {o["label"]: o["value"] for o in comp["options"]}
            values = [table.get(w, w) for w in words]
            wrong = [v for v in values if v not in table.values()]
            if wrong:
                raise StepError(f"no option '{wrong[0]}', there is: {', '.join(table)}")
        else:
            values = [self.resolve({5: 6, 6: 8, 7: 9, 8: 7}.get(comp["type"], comp["type"]), w, resolved) for w in words]
        low, high = comp.get("min_values", 1), comp.get("max_values", len(comp.get("options", [])) if comp["type"] == 22 else 1)
        if not low <= len(values) <= high and (values or comp.get("required", True)):
            raise StepError(f"pick {low} to {high} values, not {len(values)}")
        return values

    async def submit(self, words):
        if not self.modal:
            raise StepError("no form is open")
        _inter, modal, message = self.modal
        given = {}
        for word in words:
            name, sep, value = word.partition("=")
            if not sep:
                raise StepError(f"'{word}' is not field=value")
            given[name.lower()] = value
        resolved, out, number = {}, [], 0
        for comp in modal.get("components", []):
            number += 1
            if comp["type"] == 18:
                child = comp["component"]
                out.append({"type": 18, "id": number, "component": self.fill(child, comp.get("label", ""), given, resolved, number + 100)})
            elif comp["type"] == 1:
                out.append({"type": 1, "id": number, "components": [self.fill(c, c.get("label", ""), given, resolved, number + 100) for c in comp["components"]]})
            else:
                out.append({"type": comp["type"], "id": number})
        if given:
            raise StepError(f"the form has no field '{next(iter(given))}', fields: {', '.join(c['custom_id'] for _l, c in inputs_of(modal))}")
        data = {"custom_id": modal["custom_id"], "components": out}
        await self.send(5, dict(data, **({"resolved": resolved} if resolved else {})), message)

    def fill(self, comp, label, given, resolved, number):
        kind, cid = comp["type"], comp["custom_id"]
        text = given.pop(cid.lower(), None)
        text = given.pop(label.lower(), None) if text is None else text
        out = {"type": kind, "id": number, "custom_id": cid}
        needed = comp.get("required", True)
        if kind == 4:
            value = comp.get("value") or "" if text is None else text
            low, high = comp.get("min_length") or (1 if needed else 0), comp.get("max_length") or check_payload.LIMITS["text_input.length"]
            if (value or needed) and not low <= len(value) <= high:
                raise StepError(f"'{label or cid}' must have {low} to {high} characters, has {len(value)}. Discord does not let the user send that")
            return dict(out, value=value)
        if kind == 23:
            return dict(out, value=text.lower() in ("true", "yes", "1") if text is not None else bool(comp.get("default")))
        if kind == 28:
            return dict(out, value=int(text.lstrip("#"), 16) if text else comp.get("default"))
        defaults = [o["value"] for o in comp.get("options", []) if o.get("default")]
        words = [w for w in (text or "").split(",") if w] or defaults
        if needed and not words:
            raise StepError(f"'{label or cid}' is required. Discord does not let the user send that")
        if kind == 21:
            return dict(out, value=self.pick(dict(comp, max_values=1), words, resolved)[0] if words else None)
        return dict(out, values=self.pick(comp, words, resolved) if words else [])

    async def say(self, text):
        text = re.sub(r"@bot\b", f"<@{APP_ID}>", text)
        msg = self.server.make_message(self.channel, self.user, {"content": text})
        if not await self.server.announce("MESSAGE_CREATE", msg):
            self.out("note      the bot does not see messages, it did not ask for the GUILD_MESSAGES intent")
        elif not (self.server.intents or 0) & 1 << 15 and f"<@{APP_ID}>" not in text:
            self.out("note      the bot gets this message without its text, it did not ask for MESSAGE_CONTENT")
        await self.quiet(0.4)
        self.flush()

    async def react(self, emoji):
        msg = next(self.visible_messages(), None)
        if not msg:
            raise StepError("there is no message to react to")
        data = {"user_id": self.user, "channel_id": self.channel, "message_id": msg["id"], "guild_id": GUILD_ID, "burst": False, "type": 0,
                "emoji": {"id": None, "name": emoji}, "member": self.server.members[self.user], "message_author_id": msg["author"]["id"]}
        if not await self.server.dispatch("MESSAGE_REACTION_ADD", data, ["GUILD_MESSAGE_REACTIONS"]):
            self.out("note      the bot does not see reactions, it did not ask for the GUILD_MESSAGE_REACTIONS intent")
        await self.quiet(0.4)
        self.flush()

    async def join(self, name):
        uid = self.server.add_member(name)
        if not await self.server.dispatch("GUILD_MEMBER_ADD", dict(self.server.members[uid], guild_id=GUILD_ID), ["GUILD_MEMBERS"]):
            self.out("note      the bot does not see new members, it did not ask for the GUILD_MEMBERS intent")
        await self.quiet(0.4)
        self.flush()

    # expectations ---------------------------------------------------------------
    def happened(self):
        return self.server.events[self.mark:]

    def matches(self, words):
        """True when the newest action led to what the words say."""
        events = self.happened()
        kind = words[0] if words[0] in ("private", "public", "form", "error", "no-answer", "choices", "action") else ""
        text = " ".join(words[1:] if kind else words).lower()
        if kind == "no-answer":
            return self.no_answer
        if kind == "error":
            return any(e["kind"] == "error" and (not text or text in f"{e['code']} {e['text']} {e['detail']}".lower()) for e in events)
        if kind == "form":
            return any(e["kind"] == "modal" and text in describe_modal(e["data"]).lower() for e in events)
        if kind == "choices":
            return any(e["kind"] == "choices" and text in ", ".join(c["name"] for c in e["data"].get("choices", [])).lower() for e in events)
        if kind == "action":
            return any(e["kind"] == "action" and text in e["text"].lower() for e in events)
        for e in events:
            msg = e.get("message") if isinstance(e.get("message"), dict) else None
            if msg and (not kind or bool(msg["flags"] & 64) == (kind == "private")) and text in text_of(msg).lower():
                return True
        return False

    async def expect(self, words):
        if not words:
            raise StepError("expect what? For example: expect \"Pong\"")
        self.checks += 1
        if words[0] == "not":
            if self.matches(words[1:]):
                raise StepError(f"did not expect: {' '.join(words[1:])}")
        elif not await self.until(lambda: self.matches(words) or self.dead(), 2) or not self.matches(words):
            self.flush()
            raise StepError(f"expected {' '.join(words)}")
        self.flush()
        if words[0] in ("error", "no-answer"):      # asked for, so not a problem any more
            self.problems = [p for p in self.problems if not (
                p.startswith("API error") if words[0] == "error" else p.startswith(("no answer", "a deferred")))]
        self.out(f"ok        {' '.join(words)}")

    # step language ----------------------------------------------------------------
    async def step(self, line):
        """Do one line of a scenario."""
        line = line.strip()
        if not line or line.startswith("#"):
            return
        try:
            words = shlex.split(line)
        except ValueError as exc:
            raise StepError(f"{line}: {exc}") from None
        verb, rest = words[0], words[1:]
        if self.dead() and verb != "restart":
            raise StepError(f"the bot is not running any more, exit code {self.process.returncode}")
        if verb == "expect":
            await self.expect(rest)
            return
        self.steps += 1
        await self.quiet(0.02)
        self.flush()
        self.mark = len(self.server.events)
        self.no_answer = False
        who = self.server.name(self.user)
        if verb not in ("as", "in", "wait", "restart", "join"):
            self.out(f"{who:9} {line}")
        elif verb != "as" and verb != "in":
            self.out(f"          {line}")
        actions = {"click": self.click, "select": self.select, "submit": self.submit, "menu": self.context}
        if verb.startswith("/"):
            await self.slash(words)
        elif verb == "type" and rest:
            await self.slash(rest, typing=True)
        elif verb in actions and (rest or verb == "submit"):
            await actions[verb](rest)
        elif verb == "say" and rest:
            await self.say(" ".join(rest))
        elif verb == "react" and rest:
            await self.react(rest[0])
        elif verb == "join" and rest:
            await self.join(rest[0])
        elif verb == "as" and rest:
            self.user = self.person(rest[0])
        elif verb == "in" and rest:
            self.channel = self.lookup(rest[0], self.server.channels, "channel")
        elif verb == "wait" and rest:
            await asyncio.sleep(self.number(rest[0], float))
            self.flush()
        elif verb == "restart":
            await self.stop_bot()
            await self.start_bot()
        else:
            raise StepError(f"I do not know the step '{line}'")
