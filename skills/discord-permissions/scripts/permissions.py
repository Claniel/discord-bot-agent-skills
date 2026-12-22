#!/usr/bin/env python3
"""Discord permission calculator: numbers, names, invite links and "why is it Missing Permissions?".

  permissions.py number BAN_MEMBERS "Send Messages" ViewChannel     names to a number
  permissions.py names 1099511630854                                a number to names
  permissions.py invite 123456789012345678 BAN_MEMBERS SEND_MESSAGES
  permissions.py why situation.json SEND_MESSAGES                   walk through roles and overwrites
  permissions.py can situation.json ban                             role order check for ban, kick, timeout,
                                                                    nickname, give-role, edit-role

Names are accepted the way Discord (BAN_MEMBERS), discord.js (BanMembers),
discord.py (ban_members) and the Discord app ("Ban Members") write them.
situation.json holds the guild, the member and the channel as the API returns
them; see references/situation.md in the discord-permissions skill.

The bits come from permissions.json, generated from the official Discord docs.
Standard library only.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "permissions.json"), encoding="utf-8") as _fh:
    TABLE = json.load(_fh)["permissions"]
BITS = {p["name"]: 1 << p["bit"] for p in TABLE}
ALL = sum(BITS.values())
CHANNEL = sum(1 << p["bit"] for p in TABLE if p["channels"])     # the rest is server wide, like KICK_MEMBERS
VOICE_TYPES = (2, 13)
THREAD_TYPES = (10, 11, 12)

# Other names for the same bit: the Discord app, discord.py and old discord.js names.
ALIASES = {
    "readmessages": "VIEW_CHANNEL", "viewchannels": "VIEW_CHANNEL", "manageserver": "MANAGE_GUILD", "createinvite": "CREATE_INSTANT_INVITE",
    "managepermissions": "MANAGE_ROLES", "timeoutmembers": "MODERATE_MEMBERS", "usevoiceactivity": "USE_VAD",
    "usevoiceactivation": "USE_VAD", "externalemojis": "USE_EXTERNAL_EMOJIS", "externalstickers": "USE_EXTERNAL_STICKERS",
    "manageexpressions": "MANAGE_GUILD_EXPRESSIONS", "createexpressions": "CREATE_GUILD_EXPRESSIONS", "manageemojisandstickers":
    "MANAGE_GUILD_EXPRESSIONS", "manageemojis": "MANAGE_GUILD_EXPRESSIONS", "video": "STREAM", "postpolls": "SEND_POLLS",
    "createpolls": "SEND_POLLS", "usesoundboardsounds": "USE_SOUNDBOARD", "useslashcommands": "USE_APPLICATION_COMMANDS",
    "useactivities": "USE_EMBEDDED_ACTIVITIES", "viewserverinsights": "VIEW_GUILD_INSIGHTS", "mentioneveryonehereandallroles":
    "MENTION_EVERYONE", "sendtexttospeechmessages": "SEND_TTS_MESSAGES", "ban": "BAN_MEMBERS", "kick": "KICK_MEMBERS",
    "timeout": "MODERATE_MEMBERS",
}
_KNOWN = {re.sub(r"[^a-z]", "", n.lower()): n for n in BITS}
# Denying the first one silently switches the others off (docs: Implicit Permissions).
NEEDS_SEND = ("MENTION_EVERYONE", "SEND_TTS_MESSAGES", "ATTACH_FILES", "EMBED_LINKS")
ACTIONS = {"ban": "BAN_MEMBERS", "kick": "KICK_MEMBERS",
    "timeout": "MODERATE_MEMBERS", "timeout": "MODERATE_MEMBERS", "nickname": "MANAGE_NICKNAMES",
           "give-role": "MANAGE_ROLES", "edit-role": "MANAGE_ROLES"}


def find_name(text):
    key = re.sub(r"[^a-z]", "", str(text).lower())
    name = _KNOWN.get(key) or ALIASES.get(key)
    if not name:
        close = [n for k, n in _KNOWN.items() if key and (key in k or k in key)]
        raise ValueError(f"unknown permission '{text}'" + (f", did you mean {', '.join(close[:3])}?" if close else ""))
    return name


def parse(value):
    """Number, numeric string, name, or list of names to a permission number."""
    if value is None:
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, (list, tuple)):
        total = 0
        for item in value:
            total |= parse(item)
        return total
    text = str(value).strip()
    if re.fullmatch(r"\d+", text):
        return int(text)
    if re.fullmatch(r"0x[0-9a-fA-F]+", text):
        return int(text, 16)
    return parse_names(re.split(r"[|,]", text)) if text else 0


def parse_names(names):
    total = 0
    for name in names:
        total |= BITS[find_name(name)]
    return total


def names(value):
    return [n for n, bit in BITS.items() if value & bit]


def highest(member, roles):
    """The highest role of a member as (position, smaller id wins ties)."""
    own = [r for r in roles.values() if str(r["id"]) in {str(x) for x in member.get("roles", [])}]
    return max(((r.get("position", 0), -int(r["id"])) for r in own), default=(0, 0))


def timed_out(member):
    until = member.get("communication_disabled_until")
    if not until:
        return False
    try:
        when = datetime.fromisoformat(str(until).replace("Z", "+00:00"))
    except ValueError:
        return True
    return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)) > datetime.now(timezone.utc)


def walk(guild, member, channel=None):
    """Yield (step, text, permissions after the step). The last item is the result."""
    roles = {str(r["id"]): r for r in guild.get("roles", [])}
    member_id = str(member.get("id") or (member.get("user") or {}).get("id"))
    if member_id == str(guild.get("owner_id")):
        yield "owner", "is the server owner, owners can do everything", ALL
        return
    everyone = roles.get(str(guild["id"])) or next((r for r in roles.values() if r.get("name") == "@everyone"), {})
    perms = parse(everyone.get("permissions"))
    yield "base", "@everyone role", perms
    for role_id in member.get("roles", []):
        role = roles.get(str(role_id))
        if role:
            perms |= parse(role.get("permissions"))
            yield "role", f"role {role.get('name', role_id)}", perms
    if perms & BITS["ADMINISTRATOR"]:
        yield "admin", "ADMINISTRATOR skips every channel overwrite", ALL
        return
    if channel:
        over = {str(o["id"]): o for o in channel.get("permission_overwrites", [])}
        first = over.pop(str(everyone.get("id", guild["id"])), None)
        if first:
            perms = (perms & ~parse(first.get("deny"))) | parse(first.get("allow"))
            yield "channel", "channel overwrite for @everyone", perms
        allow = deny = 0
        used = []
        for role_id in member.get("roles", []):
            if str(role_id) in over:
                allow |= parse(over[str(role_id)].get("allow"))
                deny |= parse(over[str(role_id)].get("deny"))
                used.append(roles.get(str(role_id), {}).get("name", str(role_id)))
        if used:
            perms = (perms & ~deny) | allow
            yield "channel", f"channel overwrites for {', '.join(used)} (all denies first, then all allows)", perms
        if member_id in over:
            perms = (perms & ~parse(over[member_id].get("deny"))) | parse(over[member_id].get("allow"))
            yield "channel", "channel overwrite for this member", perms
    if timed_out(member):
        perms &= BITS["VIEW_CHANNEL"] | BITS["READ_MESSAGE_HISTORY"]
        yield "timeout", "is timed out, only VIEW_CHANNEL and READ_MESSAGE_HISTORY are left", perms
    if channel:
        implied, text = perms, ""
        kind = channel.get("type", 0)
        if not perms & BITS["VIEW_CHANNEL"]:
            implied, text = perms & ~CHANNEL, "cannot see the channel, so nothing else counts there"
        elif kind in VOICE_TYPES and not perms & BITS["CONNECT"]:
            implied = perms & (~CHANNEL | BITS["VIEW_CHANNEL"] | BITS["SET_VOICE_CHANNEL_STATUS"])
            text = "cannot CONNECT, so nothing else counts in this voice channel"
        else:
            if kind in THREAD_TYPES:
                implied &= ~BITS["SEND_MESSAGES"]
                if perms & BITS["SEND_MESSAGES_IN_THREADS"]:
                    implied |= BITS["SEND_MESSAGES"]
                text = "in a thread SEND_MESSAGES_IN_THREADS decides, not SEND_MESSAGES" if implied != perms else ""
            if not implied & BITS["SEND_MESSAGES"]:
                lost = implied & parse_names(NEEDS_SEND)
                if lost:
                    text = f"without SEND_MESSAGES these do not count: {', '.join(names(lost))}"
                implied &= ~lost
        if implied != perms:
            yield "implicit", text, implied


def compute(guild, member, channel=None):
    result = 0
    for _step, _text, result in walk(guild, member, channel):
        pass
    return result


def why(guild, member, channel, wanted):
    """Explain one permission: (allowed, list of lines, hint)."""
    bit, lines, before, blame = BITS[wanted], [], None, ""
    for step, text, perms in walk(guild, member, channel):
        has = bool(perms & bit)
        if step == "implicit" and has == before:
            continue        # it is about other permissions
        change = "" if has == before else (" gives it" if has else (" does not give it" if before is None else " takes it away"))
        if before is None and has:
            change = " gives it"
        lines.append(f"{'yes' if has else 'no ':3}  {text}{':' + change if change else ''}")
        if before and not has:
            blame = {"channel": f"Edit the channel permissions: {text} takes {wanted} away. Allow it there for the bot's role.",
                     "timeout": "Wait for the timeout to end or remove it.",
                     "implicit": f"Fix the missing base permission first: {text}."}.get(step, "")
        before = has
    if not before and not blame:
        blame = f"No role gives {wanted}. Turn it on for the bot's role in Server Settings > Roles, or invite the bot again with it."
    return bool(before), lines, "" if before else blame


def hierarchy(guild, actor, action, target=None, role=None):
    """Role order rules. Returns (allowed, reason)."""
    roles = {str(r["id"]): r for r in guild.get("roles", [])}
    actor_id = str(actor.get("id") or (actor.get("user") or {}).get("id"))
    need = ACTIONS[action]
    perms = compute(guild, actor)
    if not perms & BITS[need]:
        return False, f"needs {need} on one of its roles"
    if actor_id == str(guild.get("owner_id")):
        return True, "is the server owner"
    mine = highest(actor, roles)
    if action in ("give-role", "edit-role"):
        if not role:
            raise ValueError(f"'{action}' needs a \"role\" in the file")
        role = roles.get(str(role), role) if not isinstance(role, dict) else role
        if role.get("managed") and action == "give-role":
            return False, f"role {role.get('name')} belongs to an integration, nobody can give it out"
        if (role.get("position", 0), -int(role["id"])) >= mine:
            return False, (f"role {role.get('name')} (position {role.get('position')}) is not below the highest role "
                           f"of the bot (position {mine[0]}). Drag the bot's role above it in Server Settings > Roles")
        return True, f"role {role.get('name')} is below the highest role of the bot"
    if not target:
        raise ValueError(f"'{action}' needs a \"target\" member in the file")
    target_id = str(target.get("id") or (target.get("user") or {}).get("id"))
    if target_id == str(guild.get("owner_id")):
        return False, "the target is the server owner, nobody can do that to the owner"
    if action == "timeout" and compute(guild, target) & BITS["ADMINISTRATOR"]:
        return False, "the target has ADMINISTRATOR, admins cannot be timed out"
    theirs = highest(target, roles)
    if theirs >= mine:
        return False, (f"the highest role of the target (position {theirs[0]}) is not below the highest role of the bot "
                       f"(position {mine[0]}). Drag the bot's role higher in Server Settings > Roles")
    return True, f"the highest role of the target (position {theirs[0]}) is below the bot's (position {mine[0]})"


def invite(client_id, perms, scopes=("bot", "applications.commands"), guild_id=None, user_install=False):
    if not re.fullmatch(r"\d{17,20}", str(client_id)):
        raise ValueError("the client id is the 17 to 20 digit Application ID from the General Information page")
    url = f"https://discord.com/oauth2/authorize?client_id={client_id}"
    if user_install:
        return url + "&integration_type=1&scope=applications.commands"
    url += f"&permissions={perms}&integration_type=0&scope={'+'.join(scopes)}"
    return url + (f"&guild_id={guild_id}&disable_guild_select=true" if guild_id else "")


def load(path):
    with (sys.stdin if path == "-" else open(path, encoding="utf-8")) as fh:
        data = json.load(fh)
    for key in ("guild", "member"):
        if key not in data:
            raise ValueError(f"the file needs \"{key}\"")
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description="Discord permission calculator.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("number", help="permission names to a number")
    p.add_argument("names", nargs="+")
    p = sub.add_parser("names", help="a permission number to names")
    p.add_argument("number")
    p = sub.add_parser("invite", help="build an invite link")
    p.add_argument("client_id")
    p.add_argument("permissions", nargs="*", help="names or one number")
    p.add_argument("--guild", help="preselect this server")
    p.add_argument("--user-install", action="store_true", help="link that installs the app to a user account")
    p = sub.add_parser("why", help="explain one permission for a member in a channel")
    p.add_argument("file")
    p.add_argument("permission", nargs="+")
    p = sub.add_parser("can", help="check the role order for an action")
    p.add_argument("file")
    p.add_argument("action", choices=sorted(ACTIONS))
    args = ap.parse_args(argv)
    try:
        if args.cmd == "number":
            value = parse(args.names)
            print(f"{value}\n0x{value:x}\n{' | '.join(names(value))}")
        elif args.cmd == "names":
            value = parse(args.number)
            for name in names(value):
                info = next(p for p in TABLE if p["name"] == name)
                notes = ["owner needs 2FA on servers that require it"] if info.get("needs_2fa") else []
                print(f"{name:38} 1 << {info['bit']}" + (f"   ({'; '.join(notes)})" if notes else ""))
            rest = value & ~ALL
            if rest:
                print(f"unknown bits: {rest} (0x{rest:x})")
            if value & BITS["ADMINISTRATOR"]:
                print("ADMINISTRATOR already includes everything else. Most bots do not need it.")
        elif args.cmd == "invite":
            value = parse(args.permissions)
            print(invite(args.client_id, value, guild_id=args.guild, user_install=args.user_install))
            if value & BITS["ADMINISTRATOR"]:
                print("warning: ADMINISTRATOR gives whoever gets the token the whole server. Ask only for what the bot uses.", file=sys.stderr)
        elif args.cmd == "why":
            data, code = load(args.file), 0
            for wanted in map(find_name, args.permission):
                allowed, lines, hint = why(data["guild"], data["member"], data.get("channel"), wanted)
                print(f"{wanted}: {'allowed' if allowed else 'MISSING'}")
                print("\n".join("  " + line for line in lines))
                if hint:
                    print(f"  Fix: {hint}")
                    code = 1
            return code
        else:
            data = load(args.file)
            allowed, reason = hierarchy(data["guild"], data["member"], args.action, data.get("target"), data.get("role"))
            print(f"{args.action}: {'allowed' if allowed else 'NOT allowed'}, {reason}")
            return 0 if allowed else 1
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
