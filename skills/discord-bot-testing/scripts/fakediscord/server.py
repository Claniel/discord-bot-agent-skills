"""The fake Discord: one test server in memory, the REST routes a bot uses, and the gateway.

It behaves like the documented API where bots usually break: the 3 second rule
(10062), answering twice (40060), payload limits (50035), missing permissions
(50013, 50001), role order, privileged intents (4014) and a wrong token (401,
4004). Everything it does not know is answered with 404 and written down in
`unsupported`, so a gap of the fake never looks like a bug in the bot.
"""
import asyncio
import json
import os
import re
import time
import zlib
from datetime import datetime, timezone

from . import check_payload, permissions
from .wire import start_server

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "intents.json"), encoding="utf-8") as _fh:
    INTENTS = {i["name"]: i for i in json.load(_fh)["intents"]}
BIT = {name: 1 << i["bit"] for name, i in INTENTS.items()}
PRIVILEGED = [name for name, i in INTENTS.items() if i.get("privileged")]
P = permissions.BITS

APP_ID, GUILD_ID, OWNER_ID, MEMBER_ID = "900000000000000001", "900000000000000100", "900000000000000201", "900000000000000202"
GENERAL_ID, STAFF_ID, VOICE_ID = "900000000000000301", "900000000000000302", "900000000000000303"
MEMBER_ROLE, BOT_ROLE, ADMIN_ROLE = "900000000000000401", "900000000000000402", "900000000000000403"
FIRST_ANSWER = check_payload.LIMITS["interaction.first_answer_seconds"]
DEFAULT_PERMISSIONS = permissions.parse_names([
    "VIEW_CHANNEL", "SEND_MESSAGES", "SEND_MESSAGES_IN_THREADS", "CREATE_PUBLIC_THREADS", "EMBED_LINKS", "ATTACH_FILES",
    "READ_MESSAGE_HISTORY", "ADD_REACTIONS", "USE_EXTERNAL_EMOJIS", "USE_APPLICATION_COMMANDS", "CHANGE_NICKNAME", "CONNECT",
    "SPEAK", "USE_VAD", "STREAM"])

ERRORS = {
    10003: (404, "Unknown Channel"), 10004: (404, "Unknown Guild"), 10007: (404, "Unknown Member"), 10008: (404, "Unknown Message"),
    10011: (404, "Unknown Role"), 10013: (404, "Unknown User"), 10015: (404, "Unknown Webhook"), 10062: (404, "Unknown interaction"),
    10063: (404, "Unknown application command"), 40060: (400, "Interaction has already been acknowledged."),
    50001: (403, "Missing Access"), 50005: (403, "Cannot edit a message authored by another user"),
    50006: (400, "Cannot send an empty message"), 50013: (403, "Missing Permissions"), 50035: (400, "Invalid Form Body"),
}


class ApiError(Exception):
    def __init__(self, code, detail="", problems=()):
        super().__init__(code)
        self.code, self.detail, self.problems = code, detail, list(problems)

    def body(self):
        body = {"message": ERRORS[self.code][1], "code": self.code}
        if self.problems and self.code == 50035:
            tree = {}
            for p in self.problems:
                node = tree
                for part in p.path:
                    node = node.setdefault(str(part), {})
                node.setdefault("_errors", []).append({"code": p.code, "message": p.message})
            body["errors"] = tree
        return body


class Interaction:
    def __init__(self, number, token, data):
        self.id, self.token, self.payload = number, token, data
        self.created = time.monotonic()
        self.answered = None      # callback type of the first answer
        self.answer_time = None
        self.original = None      # id of the message the answer created or updated
        self.waiting = False      # deferred, no text yet
        self.modal = None
        self.choices = None
        self.changed = asyncio.Event()


class Session:
    """One gateway connection of the bot."""

    def __init__(self, ws, compress):
        self.ws, self.intents, self.shard, self.seq, self.ready = ws, 0, (0, 1), 0, False
        self.zlib = zlib.compressobj() if compress == "zlib-stream" else None

    async def send(self, op, d=None, t=None):
        if op == 0:
            self.seq += 1
        text = json.dumps({"op": op, "d": d, "s": self.seq if op == 0 else None, "t": t})
        if self.zlib:
            await self.ws.send(self.zlib.compress(text.encode()) + self.zlib.flush(zlib.Z_SYNC_FLUSH))
        else:
            await self.ws.send(text)


def now():
    return datetime.now(timezone.utc).isoformat()


class FakeDiscord:
    """Start with `await FakeDiscord().start()`. Everything the bot does lands in `events`."""

    def __init__(self, bot_permissions=DEFAULT_PERMISSIONS, portal_intents=PRIVILEGED, accept_token=True, shards=1):
        self.bot_permissions, self.portal_intents, self.accept_token, self.shards = bot_permissions, set(portal_intents), accept_token, shards
        self.sessions, self.commands, self.messages, self.interactions = [], {}, {}, {}
        self.events, self.unsupported, self.notes = [], [], []
        self.changed = asyncio.Event()
        self.library = ""
        self.intents = None
        self.port = None
        self._server = None
        self._sockets = set()
        self._last_id = (int(time.time() * 1000) - 1420070400000) << 22
        self.users = {
            APP_ID: self._user(APP_ID, "Test Bot", bot=True),
            OWNER_ID: self._user(OWNER_ID, "Ada"), MEMBER_ID: self._user(MEMBER_ID, "Ben"),
        }
        self.roles = {r["id"]: r for r in (
            self._role(GUILD_ID, "@everyone", 0, DEFAULT_PERMISSIONS), self._role(MEMBER_ROLE, "Member", 1, 0),
            self._role(BOT_ROLE, "Test Bot", 2, bot_permissions, managed=True), self._role(ADMIN_ROLE, "Admin", 3, P["ADMINISTRATOR"]))}
        self.members = {APP_ID: self._member(APP_ID, [BOT_ROLE]), OWNER_ID: self._member(OWNER_ID, [ADMIN_ROLE]),
                        MEMBER_ID: self._member(MEMBER_ID, [MEMBER_ROLE])}
        hidden = [{"id": GUILD_ID, "type": 0, "allow": "0", "deny": str(P["VIEW_CHANNEL"])}]
        self.channels = {c["id"]: c for c in (
            self._channel(GENERAL_ID, "general", 0), self._channel(STAFF_ID, "staff", 0, hidden), self._channel(VOICE_ID, "Voice", 2))}

    # objects -----------------------------------------------------------------
    def new_id(self):
        self._last_id = max(self._last_id + 1, (int(time.time() * 1000) - 1420070400000) << 22)
        return str(self._last_id)

    def _user(self, uid, name, bot=False):
        user = {"id": uid, "username": name.lower().replace(" ", "_"), "global_name": None if bot else name, "discriminator": "0",
                "avatar": None, "public_flags": 0}
        if bot:
            user.update(username=name, bot=True, discriminator="0001", verified=True, mfa_enabled=True, flags=0, email=None)
        return user

    def _role(self, rid, name, position, perms, managed=False):
        role = {"id": rid, "name": name, "position": position, "permissions": str(perms), "color": 0, "hoist": False, "managed": managed,
                "colors": {"primary_color": 0, "secondary_color": None, "tertiary_color": None}, "mentionable": False, "flags": 0,
                "icon": None, "unicode_emoji": None}
        if managed:
            role["tags"] = {"bot_id": APP_ID}
        return role

    def _member(self, uid, roles):
        return {"user": self.users[uid], "nick": None, "avatar": None, "roles": roles, "joined_at": now(), "premium_since": None,
                "deaf": False, "mute": False, "pending": False, "flags": 0, "communication_disabled_until": None}

    def _channel(self, cid, name, kind, overwrites=()):
        chan = {"id": cid, "type": kind, "guild_id": GUILD_ID, "name": name, "position": len(name), "permission_overwrites": list(overwrites),
                "parent_id": None, "nsfw": False, "flags": 0, "rate_limit_per_user": 0, "last_message_id": None}
        chan.update({"topic": None} if kind == 0 else {"bitrate": 64000, "user_limit": 0, "rtc_region": None})
        return chan

    def add_member(self, name):
        uid = self.new_id()
        self.users[uid] = self._user(uid, name)
        self.members[uid] = self._member(uid, [MEMBER_ROLE])
        return uid

    def guild(self):
        return {"id": GUILD_ID, "name": "Test Server", "icon": None, "splash": None, "discovery_splash": None, "owner_id": OWNER_ID,
                "afk_channel_id": None, "afk_timeout": 300, "verification_level": 1, "default_message_notifications": 1,
                "explicit_content_filter": 0, "roles": list(self.roles.values()), "emojis": [], "features": [], "mfa_level": 0,
                "application_id": None, "system_channel_id": GENERAL_ID, "system_channel_flags": 0, "rules_channel_id": None,
                "max_members": 500000, "vanity_url_code": None, "description": None, "banner": None, "premium_tier": 0,
                "premium_subscription_count": 0, "preferred_locale": "en-US", "public_updates_channel_id": None, "nsfw_level": 0,
                "stickers": [], "premium_progress_bar_enabled": False, "safety_alerts_channel_id": None}

    def compute(self, uid, channel_id=None):
        guild = {"id": GUILD_ID, "owner_id": OWNER_ID, "roles": list(self.roles.values())}
        return permissions.compute(guild, self.members[uid], self.channels.get(channel_id))

    def member_payload(self, uid, channel_id):
        return dict(self.members[uid], permissions=str(self.compute(uid, channel_id)))

    # log ---------------------------------------------------------------------
    def log(self, kind, **data):
        if data.get("message"):     # as it was at this moment, later edits change the original
            data["message"] = json.loads(json.dumps(data["message"]))
        event = dict(data, kind=kind, at=time.monotonic())
        self.events.append(event)
        self.changed.set()
        return event

    # gateway -----------------------------------------------------------------
    async def dispatch(self, event, data, intents=()):
        """Send an event to every shard that may see it. Returns False when no intent covers it."""
        sent = False
        for s in list(self.sessions):
            if s.ready and (not intents or any(s.intents & BIT[i] for i in intents)) and self._owns_guild(s):
                await s.send(0, data, event)
                sent = True
        return sent

    @staticmethod
    def _owns_guild(session):
        return (int(GUILD_ID) >> 22) % session.shard[1] == session.shard[0]

    async def on_websocket(self, ws, req):
        self._sockets.add(ws)
        session = Session(ws, req.query.get("compress"))
        try:
            await session.send(10, {"heartbeat_interval": 41250, "_trace": []})
            while True:
                raw = await ws.recv()
                if raw is None:
                    break
                try:
                    msg = json.loads(raw)
                except ValueError:
                    await ws.close(4002, "Decode error")
                    break
                await self._gateway_message(session, msg)
        finally:
            self._sockets.discard(ws)
            if session in self.sessions:
                self.sessions.remove(session)
                self.log("offline", code=ws.close_code)

    async def _gateway_message(self, s, msg):
        op, d = msg.get("op"), msg.get("d")
        if op == 1:
            await s.send(11)
        elif op == 2:
            await self._identify(s, d)
        elif op == 6:
            await s.send(9, False)
        elif not s.ready:
            await s.ws.close(4003, "Not authenticated")
        elif op == 3:
            self.log("presence", status=d.get("status"), activities=[a.get("name") for a in d.get("activities") or [] if a])
        elif op == 4:
            self.log("voice", channel=d.get("channel_id"))
            self.unsupported.append("joining a voice channel")
        elif op == 8:
            wanted = d.get("user_ids") or []
            wanted = [wanted] if isinstance(wanted, str) else wanted
            found = [m for uid, m in self.members.items() if (uid in wanted if wanted else
                     m["user"]["username"].startswith((d.get("query") or "").lower()))]
            await s.send(0, {"guild_id": GUILD_ID, "members": found, "chunk_index": 0, "chunk_count": 1, "nonce": d.get("nonce"),
                             "presences": [], "not_found": [u for u in wanted if u not in self.members]}, "GUILD_MEMBERS_CHUNK")

    async def _identify(self, s, d):
        s.intents = d.get("intents") or 0
        s.shard = tuple(d.get("shard") or (0, 1))
        self.intents = s.intents
        asked = [n for n in PRIVILEGED if s.intents & BIT[n]]
        if not self.accept_token:
            self.log("refused", code=4004)
            await s.ws.close(4004, "Authentication failed.")
        elif s.intents & ~sum(BIT.values()):
            self.log("refused", code=4013)
            await s.ws.close(4013, "Invalid intent(s).")
        elif set(asked) - self.portal_intents:
            self.log("refused", code=4014, intents=sorted(set(asked) - self.portal_intents))
            await s.ws.close(4014, "Disallowed intent(s).")
        else:
            s.ready = True
            self.sessions.append(s)
            mine = self._owns_guild(s)
            await s.send(0, {"v": 10, "user": self.users[APP_ID], "guilds": [{"id": GUILD_ID, "unavailable": True}] if mine else [],
                             "session_id": f"fake-{s.shard[0]}", "resume_gateway_url": self.gateway_url, "shard": list(s.shard),
                             "application": {"id": APP_ID, "flags": 0}, "private_channels": [], "relationships": [], "_trace": []}, "READY")
            if mine and s.intents & BIT["GUILDS"]:
                everyone = s.intents & BIT["GUILD_MEMBERS"]
                await s.send(0, dict(self.guild(), channels=[self.visible(c) for c in self.channels.values()], threads=[],
                                     members=list(self.members.values()) if everyone else [self.members[APP_ID]], presences=[],
                                     voice_states=[], stage_instances=[], guild_scheduled_events=[], soundboard_sounds=[],
                                     member_count=len(self.members), joined_at=now(), large=False, unavailable=False), "GUILD_CREATE")
            self.log("online", shard=list(s.shard), home=mine, intents=[n for n in BIT if s.intents & BIT[n]], privileged=asked)

    def visible(self, channel):
        """Channels the bot cannot view arrive without their name since November 16, 2026."""
        if self.compute(APP_ID, channel["id"]) & P["VIEW_CHANNEL"]:
            return channel
        return dict(channel, name="___hidden___", flags=channel["flags"] | 1 << 17,
                    permission_overwrites=[{"id": GUILD_ID, "type": 0, "allow": "0", "deny": str(P["VIEW_CHANNEL"])}])

    # messages ----------------------------------------------------------------
    def make_message(self, channel_id, author_id, data, files=(), **extra):
        mid = self.new_id()
        content = data.get("content") or ""
        msg = {"id": mid, "channel_id": channel_id, "author": self.users[author_id], "content": content, "timestamp": now(),
               "edited_timestamp": None, "tts": bool(data.get("tts")), "mention_everyone": False,
               "mentions": [self.users[u] for u in re.findall(r"<@!?(\d+)>", content) if u in self.users],
               "mention_roles": [r for r in re.findall(r"<@&(\d+)>", content) if r in self.roles], "pinned": False, "type": 0,
               "attachments": [], "embeds": [], "components": [], "flags": data.get("flags") or 0}
        if (data.get("message_reference") or {}).get("message_id"):
            ref = data["message_reference"]["message_id"]
            msg.update(type=19, message_reference={"type": 0, "channel_id": channel_id, "guild_id": GUILD_ID, "message_id": ref},
                       referenced_message=self.find(channel_id, ref, soft=True))
        msg.update(extra)
        self.apply(msg, data, files)
        self.messages.setdefault(channel_id, {})[mid] = msg
        self.channels[channel_id]["last_message_id"] = mid
        return msg

    def apply(self, msg, data, files=()):
        """Copy the fields a bot can set into a message, the way the API returns them."""
        if "content" in data:
            msg["content"] = data["content"] or ""
        if "embeds" in data:
            msg["embeds"] = [dict(e, type="rich") for e in check_payload.without_null(data["embeds"] or [])]
        if data.get("flags"):
            msg["flags"] |= data["flags"]
        if "components" in data:
            msg["components"] = json.loads(json.dumps(check_payload.without_null(data["components"] or [])))
            used = {c["id"] for c in walk_components(msg["components"]) if c.get("id")}
            number = 0
            for comp in walk_components(msg["components"]):
                if not comp.get("id"):
                    number += 1
                    while number in used:
                        number += 1
                    comp["id"] = number
        for f in files:
            aid = self.new_id()
            msg["attachments"].append({"id": aid, "filename": f["filename"], "size": f["size"], "content_type": "application/octet-stream",
                                       "url": f"https://cdn.discordapp.com/attachments/{msg['channel_id']}/{aid}/{f['filename']}",
                                       "proxy_url": f"https://media.discordapp.net/attachments/{msg['channel_id']}/{aid}/{f['filename']}"})

    def find(self, channel_id, mid, soft=False):
        msg = self.messages.get(channel_id, {}).get(mid)
        if not msg and not soft:
            raise ApiError(10008)
        return msg

    async def announce(self, event, msg):
        """MESSAGE_CREATE or MESSAGE_UPDATE on the gateway. Ephemeral messages never go there."""
        if msg["flags"] & check_payload.EPHEMERAL:
            return False
        data = dict(msg, guild_id=GUILD_ID)
        uid = msg["author"]["id"]
        if uid in self.members:
            data["member"] = {k: v for k, v in self.members[uid].items() if k != "user"}
        sent = False
        for s in list(self.sessions):
            if not (s.ready and s.intents & BIT["GUILD_MESSAGES"]):
                continue
            mentioned = any(u["id"] == APP_ID for u in msg["mentions"])
            shown = data if s.intents & BIT["MESSAGE_CONTENT"] or uid == APP_ID or mentioned else dict(
                data, content="", embeds=[], attachments=[], components=[])
            await s.send(0, shown, event)
            sent = True
        return sent

    # interactions -------------------------------------------------------------
    async def interact(self, uid, channel_id, kind, data, message=None):
        """Send an INTERACTION_CREATE for a user and return the Interaction."""
        number, token = self.new_id(), f"fake-interaction-{len(self.interactions) + 1}"
        payload = {"id": number, "application_id": APP_ID, "type": kind, "token": token, "version": 1, "data": data, "guild_id": GUILD_ID,
                   "guild": {"id": GUILD_ID, "locale": "en-US", "features": []}, "channel_id": channel_id,
                   "channel": dict(self.channels[channel_id], permissions=str(self.compute(uid, channel_id))),
                   "member": self.member_payload(uid, channel_id), "locale": "en-US", "guild_locale": "en-US",
                   "app_permissions": str(self.compute(APP_ID, channel_id)), "entitlements": [], "context": 0,
                   "authorizing_integration_owners": {"0": GUILD_ID}, "attachment_size_limit": check_payload.LIMITS["message.file_mib"] * 2 ** 20}
        if message:
            payload["message"] = message
        inter = Interaction(number, token, payload)
        self.interactions[token] = inter
        await self.dispatch("INTERACTION_CREATE", payload)
        return inter

    def interaction(self, token):
        return self.interactions.get(token)

    async def answer(self, req, number, token):
        inter = self.interaction(token)
        body = req.json()
        late = inter and not inter.answered and time.monotonic() - inter.created > FIRST_ANSWER
        if not inter or inter.id != number or late:
            raise ApiError(10062, f"answered after {time.monotonic() - inter.created:.1f} s, Discord waits {FIRST_ANSWER} s" if late else "")
        if inter.answered:
            raise ApiError(40060, "the interaction already has an answer, use a follow up or edit it")
        kind, data = body.get("type"), body.get("data") or {}
        shown = inter.payload.get("message")
        if kind == 7 and shown and shown["flags"] & check_payload.V2_FLAG:      # the flag stays on a message for good
            body = dict(body, data=dict(data, flags=(data.get("flags") or 0) | check_payload.V2_FLAG))
        self.refuse_bad(check_payload.check("response", body))
        source = inter.payload["type"]
        if (kind in (6, 7) and source not in (3, 5)) or (kind == 9 and source == 5) or (source == 4) != (kind == 8):
            raise ApiError(50035, f"callback type {kind} is not possible for this interaction")
        msg = None
        if kind in (4, 5):
            data = data if kind == 4 else {"flags": (data.get("flags") or 0) | 1 << 7}
            msg = self.make_message(inter.payload["channel_id"], APP_ID, data, req.files, **self.origin(inter))
        elif kind == 7 or kind == 6:
            msg = inter.payload.get("message")
            if not msg:
                raise ApiError(50035, "there is no message to update")
            if kind == 7:
                self.apply(msg, data, req.files)
        inter.answered, inter.answer_time = kind, time.monotonic() - inter.created
        inter.original = msg and msg["id"]
        inter.waiting = kind in (5, 6)
        if kind == 9:
            inter.modal = data = check_payload.without_null(data)
        inter.choices = data.get("choices") if kind == 8 else None
        self.log({4: "reply", 5: "defer", 6: "defer-update", 7: "update", 8: "choices", 9: "modal"}[kind], interaction=inter,
                 message=msg if kind in (4, 7) else None, data=data)
        if kind in (4, 7):
            await self.announce("MESSAGE_CREATE" if kind == 4 else "MESSAGE_UPDATE", msg)
        inter.changed.set()
        if req.query.get("with_response") not in ("true", "1"):
            return 204, None
        result = {"interaction": {"id": inter.id, "type": source, "response_message_id": msg and msg["id"],
                                  "response_message_loading": kind == 5, "response_message_ephemeral": bool(msg and msg["flags"] & 64)}}
        if msg:
            result["resource"] = {"type": kind, "message": msg}
        return 200, result

    def origin(self, inter):
        data = inter.payload["data"]
        user = inter.payload["member"]["user"]
        extra = {"application_id": APP_ID, "webhook_id": APP_ID, "interaction_metadata": {
            "id": inter.id, "type": inter.payload["type"], "user": user, "authorizing_integration_owners": {"0": GUILD_ID}}}
        if inter.payload["type"] == 2:
            extra.update(type=20, interaction={"id": inter.id, "type": 2, "name": data["name"], "user": user})
        return extra

    async def webhook(self, req, token, mid):
        inter = self.interaction(token)
        if not inter:
            raise ApiError(10015)
        channel = inter.payload["channel_id"]
        if req.method == "POST" and not mid:
            if not inter.answered:
                raise ApiError(10015, "follow up before the first answer, reply or defer first")
            body = req.json()
            self.refuse_bad(check_payload.check("message", dict(body, files=req.files)))
            if inter.waiting and inter.answered == 5:       # documented: the first follow up fills the deferred reply
                return 200, await self.edit(inter, inter.original, body, req.files)
            msg = self.make_message(channel, APP_ID, body, req.files, **self.origin(inter))
            self.log("follow-up", interaction=inter, message=msg)
            await self.announce("MESSAGE_CREATE", msg)
            inter.changed.set()
            return 200, msg
        if not inter.answered:
            raise ApiError(10015, "there is no answer yet, reply or defer first")
        target = inter.original if mid == "@original" else mid
        if not target:
            raise ApiError(10008)
        if req.method == "GET":
            return 200, self.find(channel, target)
        if req.method == "DELETE":
            self.find(channel, target)
            del self.messages[channel][target]
            self.log("delete", interaction=inter, message_id=target)
            return 204, None
        body = req.json()
        self.refuse_bad(check_payload.check("edit", dict(body, flags=(body.get("flags") or 0) | self.find(channel, target)["flags"] & 1 << 15)))
        return 200, await self.edit(inter, target, body, req.files)

    async def edit(self, inter, mid, body, files):
        msg = self.find(inter.payload["channel_id"], mid)
        self.apply(msg, body, files)
        first = inter.waiting and mid == inter.original
        if first:
            inter.waiting = False
            msg["flags"] &= ~(1 << 7)
        else:
            msg["edited_timestamp"] = now()
        self.log("reply" if first and inter.answered == 5 else "edit", interaction=inter, message=msg, deferred=first)
        await self.announce("MESSAGE_UPDATE", msg)
        inter.changed.set()
        return msg

    @staticmethod
    def refuse_bad(problems):
        errors = [p for p in problems if p.level == "error"]
        if errors:
            raise ApiError(50006 if errors[0].code == "50006" else 50035, "; ".join(
                f"{check_payload.dotted(p.path)}: {p.message}" for p in errors[:3]), errors)

    # REST --------------------------------------------------------------------
    async def on_request(self, req):
        path = re.sub(r"^/api(/v\d+)?", "", req.path)
        agent = req.headers.get("user-agent", "")
        m = re.search(r"discord\.py (\S+)\)|discord\.js/([\d.]+)", agent)
        if m:
            self.library = f"discord.py {m.group(1)}" if m.group(1) else f"discord.js {m.group(2)}"
        if not self.accept_token and "authorization" in req.headers:
            return 401, {"message": "401: Unauthorized", "code": 0}, {}
        try:
            for method, pattern, handler in ROUTES:
                m = re.fullmatch(pattern, path)
                if m and method == req.method:
                    status, body = await handler(self, req, *m.groups())
                    return status, body, {}
        except ApiError as exc:
            self.log("error", code=exc.code, method=req.method, path=path, detail=exc.detail, text=ERRORS[exc.code][1])
            return ERRORS[exc.code][0], exc.body(), {}
        self.unsupported.append(f"{req.method} {re.sub(r'[0-9]{17,20}', '{id}', path)}")
        self.changed.set()
        return 404, {"message": "The fake Discord does not support this route", "code": 0}, {}

    def need(self, channel_id, *names):
        """Raise the error the real API gives when the bot may not do this."""
        if channel_id and channel_id not in self.channels:
            raise ApiError(10003)
        perms = self.compute(APP_ID, channel_id)
        if channel_id and not perms & P["VIEW_CHANNEL"]:
            raise ApiError(50001, f"the bot needs VIEW_CHANNEL in #{self.channels[channel_id]['name']}")
        for name in names:
            if not perms & P[name]:
                raise ApiError(50013, f"the bot needs {name}")

    def above(self, uid, action):
        if uid not in self.members:
            raise ApiError(10007)
        guild = {"id": GUILD_ID, "owner_id": OWNER_ID, "roles": list(self.roles.values())}
        ok, reason = permissions.hierarchy(guild, self.members[APP_ID], action, target=self.members[uid])
        if not ok:
            raise ApiError(50013, reason)

    async def me(self, _req):
        return 200, self.users[APP_ID]

    async def application(self, _req):
        return 200, {"id": APP_ID, "name": "Test Bot", "icon": None, "description": "", "bot_public": True, "bot_require_code_grant": False,
                     "verify_key": "0" * 64, "flags": 0, "owner": self.users[OWNER_ID], "team": None, "summary": "",
                     "approximate_guild_count": 1, "integration_types_config": {"0": {}}}

    async def gateway(self, _req):
        return 200, {"url": self.gateway_url, "shards": self.shards, "session_start_limit": {
            "total": 1000, "remaining": 999, "reset_after": 14400000, "max_concurrency": 1}}

    async def get_commands(self, _req, _app, _g=None, guild=None):
        return 200, list(self.commands.get(guild and GUILD_ID, {}).values())

    async def put_commands(self, req, _app, _g=None, guild=None):
        body = req.json()
        self.refuse_bad(check_payload.check("commands", body))
        store = self.commands[guild and GUILD_ID] = {}
        for cmd in body:
            self._store(store, cmd, guild)
        self.log("commands", names=[c["name"] for c in body], scope="server" if guild else "global")
        return 200, list(store.values())

    async def post_command(self, req, _app, _g=None, guild=None):
        body = req.json()
        self.refuse_bad(check_payload.check("commands", body))
        cmd = self._store(self.commands.setdefault(guild and GUILD_ID, {}), body, guild)
        self.log("commands", names=[cmd["name"]], scope="server" if guild else "global")
        return 201, cmd

    async def one_command(self, req, _app, _g, guild, cid):
        store = self.commands.get(guild and GUILD_ID, {})
        if cid not in store:
            raise ApiError(10063)
        if req.method == "DELETE":
            del store[cid]
            return 204, None
        if req.method == "PATCH":
            body = dict(store[cid], **req.json())
            self.refuse_bad(check_payload.check("commands", body))
            store[cid] = body
        return 200, store[cid]

    def _store(self, store, cmd, guild):
        cmd = dict(cmd)
        cmd.setdefault("type", 1)
        cmd.setdefault("description", "")
        old = next((c for c in store.values() if (c["name"], c["type"]) == (cmd["name"], cmd["type"])), {})
        cmd.update(id=old.get("id") or self.new_id(), application_id=APP_ID, version=self.new_id(), nsfw=cmd.get("nsfw") or False,
                   default_member_permissions=cmd.get("default_member_permissions"), dm_permission=True)
        if guild:
            cmd["guild_id"] = GUILD_ID
        store[cmd["id"]] = cmd
        return cmd

    async def callback(self, req, number, token):
        return await self.answer(req, number, token)

    async def webhook_route(self, req, _app, token, _m=None, mid=None):
        return await self.webhook(req, token, mid)

    async def create_message(self, req, cid):
        self.need(cid, "SEND_MESSAGES")
        body = req.json()
        self.refuse_bad(check_payload.check("message", dict(body, files=req.files)))
        if body.get("embeds"):
            self.need(cid, "EMBED_LINKS")
        if req.files:
            self.need(cid, "ATTACH_FILES")
        msg = self.make_message(cid, APP_ID, body, req.files)
        self.log("message", message=msg)
        await self.announce("MESSAGE_CREATE", msg)
        return 200, msg

    async def list_messages(self, req, cid):
        self.need(cid, "READ_MESSAGE_HISTORY")
        shown = [m for m in self.messages.get(cid, {}).values() if not m["flags"] & 64]
        return 200, shown[::-1][: int(req.query.get("limit", 50))]

    async def one_message(self, req, cid, mid):
        self.need(cid)
        msg = self.find(cid, mid)
        mine = msg["author"]["id"] == APP_ID
        if req.method == "PATCH":
            if not mine:
                raise ApiError(50005)
            body = req.json()
            self.refuse_bad(check_payload.check("edit", dict(body, flags=(body.get("flags") or 0) | msg["flags"] & 1 << 15)))
            self.apply(msg, body, req.files)
            msg["edited_timestamp"] = now()
            self.log("edit", message=msg)
            await self.announce("MESSAGE_UPDATE", msg)
        elif req.method == "DELETE":
            if not mine:
                self.need(cid, "MANAGE_MESSAGES")
            del self.messages[cid][mid]
            self.log("delete", message_id=mid)
            await self.dispatch("MESSAGE_DELETE", {"id": mid, "channel_id": cid, "guild_id": GUILD_ID}, ["GUILD_MESSAGES"])
            return 204, None
        return 200, msg

    async def bulk_delete(self, req, cid):
        self.need(cid, "MANAGE_MESSAGES")
        ids = req.json().get("messages", [])
        for mid in ids:
            self.messages.get(cid, {}).pop(mid, None)
        self.log("action", text=f"deleted {len(ids)} messages")
        return 204, None

    async def reaction(self, req, cid, mid, emoji):
        self.need(cid, "READ_MESSAGE_HISTORY", *(["ADD_REACTIONS"] if req.method == "PUT" else []))
        self.find(cid, mid)
        self.log("action", text=f"{'reacted with' if req.method == 'PUT' else 'removed reaction'} {emoji}")
        return 204, None

    async def typing(self, _req, cid):
        self.need(cid, "SEND_MESSAGES")
        return 204, None

    async def get_channel(self, _req, cid):
        self.need(cid)
        return 200, self.channels[cid]

    async def get_guild(self, _req, _gid):
        return 200, dict(self.guild(), approximate_member_count=len(self.members), approximate_presence_count=1)

    async def get_channels(self, _req, _gid):
        return 200, [c for c in self.channels.values() if self.compute(APP_ID, c["id"]) & P["VIEW_CHANNEL"]]

    async def get_roles(self, _req, _gid):
        return 200, list(self.roles.values())

    async def get_user(self, _req, uid):
        if uid not in self.users:
            raise ApiError(10013)
        return 200, self.users[uid]

    async def member(self, req, _gid, uid):
        if uid not in self.members:
            raise ApiError(10007)
        member = self.members[uid]
        if req.method == "PATCH":
            body = req.json()
            if "communication_disabled_until" in body:
                self.above(uid, "timeout")
                self.log("action", text=f"{'timed out' if body['communication_disabled_until'] else 'ended the timeout of'} {self.name(uid)}")
            if "nick" in body:
                self.above(uid, "nickname")
                self.log("action", text=f"set the nickname of {self.name(uid)} to {body['nick']!r}")
            member.update({k: v for k, v in body.items() if k in member and k != "user"})
        elif req.method == "DELETE":
            self.above(uid, "kick")
            del self.members[uid]
            self.log("action", text=f"kicked {self.name(uid)}")
            await self.dispatch("GUILD_MEMBER_REMOVE", {"guild_id": GUILD_ID, "user": self.users[uid]}, ["GUILD_MEMBERS"])
            return 204, None
        return 200, member

    async def ban(self, req, _gid, uid):
        if req.method == "PUT":
            if uid in self.members:
                self.above(uid, "ban")
            self.need(None, "BAN_MEMBERS")
            self.members.pop(uid, None)
        self.log("action", text=f"{'banned' if req.method == 'PUT' else 'unbanned'} {self.name(uid)}")
        return 204, None

    async def member_role(self, req, _gid, uid, rid):
        if uid not in self.members:
            raise ApiError(10007)
        if rid not in self.roles:
            raise ApiError(10011)
        guild = {"id": GUILD_ID, "owner_id": OWNER_ID, "roles": list(self.roles.values())}
        ok, reason = permissions.hierarchy(guild, self.members[APP_ID], "give-role", role=rid)
        if not ok:
            raise ApiError(50013, reason)
        roles = [r for r in self.members[uid]["roles"] if r != rid]
        self.members[uid]["roles"] = roles + ([rid] if req.method == "PUT" else [])
        verb = "gave" if req.method == "PUT" else "took"
        self.log("action", text=f"{verb} role {self.roles[rid]['name']} {'to' if verb == 'gave' else 'from'} {self.name(uid)}")
        await self.dispatch("GUILD_MEMBER_UPDATE", dict(self.members[uid], guild_id=GUILD_ID), ["GUILD_MEMBERS"])
        return 204, None

    async def open_dm(self, req):
        uid = str(req.json().get("recipient_id"))
        if uid not in self.users:
            raise ApiError(10013)
        cid = f"8{uid[1:]}"
        self.channels.setdefault(cid, {"id": cid, "type": 1, "name": f"DM with {self.name(uid)}", "recipients": [self.users[uid]],
                                       "last_message_id": None, "flags": 0, "permission_overwrites": []})
        return 200, {k: v for k, v in self.channels[cid].items() if k not in ("name", "permission_overwrites")}

    async def thread(self, req, cid, _m=None, mid=None):
        self.need(cid, "CREATE_PUBLIC_THREADS")
        body = req.json()
        tid = mid or self.new_id()
        self.channels[tid] = dict(self._channel(tid, body.get("name", "thread"), 11), parent_id=cid, owner_id=APP_ID, member_count=1,
                                  message_count=0, total_message_sent=0, thread_metadata={
                                      "archived": False, "auto_archive_duration": 1440, "archive_timestamp": now(), "locked": False})
        self.log("action", text=f"started the thread {body.get('name')!r}")
        return 201, self.channels[tid]

    def name(self, uid):
        user = self.users.get(uid)
        return (user["global_name"] or user["username"]) if user else uid

    # lifecycle ----------------------------------------------------------------
    @property
    def api_url(self):
        return f"http://127.0.0.1:{self.port}/api"

    @property
    def gateway_url(self):
        return f"ws://127.0.0.1:{self.port}/gateway"

    async def start(self, port=0):
        self._server = await start_server(self.on_request, self.on_websocket, port=port)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def stop(self):
        for ws in list(self._sockets):
            await ws.close(1001, "fake Discord stops")
            ws.writer.close()
        self._server.close()


def walk_components(comps):
    """Every component in a list, also the nested ones."""
    for comp in comps or []:
        if isinstance(comp, dict) and "type" in comp:
            yield comp
            yield from walk_components(comp.get("components"))
            for key in ("accessory", "component"):
                if comp.get(key):
                    yield from walk_components([comp[key]])
            for key in ("items", "groups"):
                for item in comp.get(key) or []:
                    yield from walk_components(item.get("components"))


_ID = r"(\d+)"
_APP = r"/applications/(\d+)(/guilds/(\d+))?/commands"
_HOOK = r"/webhooks/(\d+)/([^/]+)"
F = FakeDiscord
ROUTES = [
    ("GET", r"/users/@me", F.me), ("GET", r"/oauth2/applications/@me", F.application), ("GET", r"/applications/@me", F.application),
    ("GET", r"/gateway(?:/bot)?", F.gateway),
    ("GET", _APP, F.get_commands), ("PUT", _APP, F.put_commands), ("POST", _APP, F.post_command),
    ("GET", _APP + "/" + _ID, F.one_command), ("PATCH", _APP + "/" + _ID, F.one_command), ("DELETE", _APP + "/" + _ID, F.one_command),
    ("POST", r"/interactions/(\d+)/([^/]+)/callback", F.callback),
    ("POST", _HOOK, F.webhook_route), ("GET", _HOOK + r"(/messages/([^/]+))", F.webhook_route),
    ("PATCH", _HOOK + r"(/messages/([^/]+))", F.webhook_route), ("DELETE", _HOOK + r"(/messages/([^/]+))", F.webhook_route),
    ("POST", rf"/channels/{_ID}/messages", F.create_message), ("GET", rf"/channels/{_ID}/messages", F.list_messages),
    ("GET", rf"/channels/{_ID}/messages/{_ID}", F.one_message), ("PATCH", rf"/channels/{_ID}/messages/{_ID}", F.one_message),
    ("DELETE", rf"/channels/{_ID}/messages/{_ID}", F.one_message), ("POST", rf"/channels/{_ID}/messages/bulk-delete", F.bulk_delete),
    ("PUT", rf"/channels/{_ID}/messages/{_ID}/reactions/([^/]+)/@me", F.reaction),
    ("DELETE", rf"/channels/{_ID}/messages/{_ID}/reactions/([^/]+)/@me", F.reaction),
    ("POST", rf"/channels/{_ID}/typing", F.typing), ("GET", rf"/channels/{_ID}", F.get_channel),
    ("POST", rf"/channels/{_ID}/threads", F.thread), ("POST", rf"/channels/{_ID}(/messages/{_ID})/threads", F.thread),
    ("GET", rf"/guilds/{_ID}", F.get_guild), ("GET", rf"/guilds/{_ID}/channels", F.get_channels), ("GET", rf"/guilds/{_ID}/roles", F.get_roles),
    ("GET", rf"/guilds/{_ID}/members/{_ID}", F.member), ("PATCH", rf"/guilds/{_ID}/members/{_ID}", F.member),
    ("DELETE", rf"/guilds/{_ID}/members/{_ID}", F.member), ("PUT", rf"/guilds/{_ID}/members/{_ID}/roles/{_ID}", F.member_role),
    ("DELETE", rf"/guilds/{_ID}/members/{_ID}/roles/{_ID}", F.member_role),
    ("PUT", rf"/guilds/{_ID}/bans/{_ID}", F.ban), ("DELETE", rf"/guilds/{_ID}/bans/{_ID}", F.ban),
    ("GET", rf"/users/{_ID}", F.get_user), ("POST", r"/users/@me/channels", F.open_dm),
]
