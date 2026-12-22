#!/usr/bin/env python3
"""Compare permissions.py with the real libraries on random servers.

  crosscheck_permissions.py     needs discord.py, and node with discord.js

Every case is a server with roles, overwrites and a member. The calculator,
discord.py (`permissions_for`) and discord.js (`permissionsFor`) must agree.
"""
import json
import os
import random
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "shared"))
import permissions as P  # noqa: E402

GUILD, OWNER, MEMBER = "900000000000000100", "900000000000000201", "900000000000000202"
JS = r"""
const { ChannelType, Client, PermissionFlagsBits, PermissionsBitField } = require('discord.js');
const { TextChannel, VoiceChannel, Guild, GuildMember } = require('discord.js');
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const client = new Client({ intents: [] });
const cases = input.cases.map(({ guild, member, channel }) => {
  const g = new Guild(client, { ...guild, unavailable: false, channels: [], members: [], emojis: [], stickers: [], threads: [] });
  const m = g.members._add({ ...member, user: { id: member.id, username: 'x' } });
  const c = new (channel.type === 2 ? VoiceChannel : TextChannel)(g, channel, client);
  return c.permissionsFor(m).bitfield.toString();
});
process.stdout.write(JSON.stringify({ names: Object.fromEntries(Object.entries(PermissionFlagsBits).map(([k, v]) => [k, v.toString()])), cases }), () => process.exit(0));
"""


def make_case(rng):
    names = list(P.BITS)

    def some(chance):
        return str(sum(P.BITS[n] for n in names if n != "ADMINISTRATOR" and rng.random() < chance))
    roles = [{"id": GUILD, "name": "@everyone", "position": 0, "permissions": some(0.6)}]
    for i in range(rng.randint(0, 4)):
        admin = P.BITS["ADMINISTRATOR"] if rng.random() < 0.06 else 0
        roles.append({"id": str(900000000000000400 + i), "name": f"r{i}", "position": i + 1, "permissions": str(int(some(0.3)) | admin)})
    for r in roles:
        r.update(color=0, colors={"primary_color": 0, "secondary_color": None, "tertiary_color": None}, hoist=False, managed=False, mentionable=False, flags=0)
    mine = [r["id"] for r in roles[1:] if rng.random() < 0.6]
    over = [{"id": r["id"], "type": 0, "allow": some(0.1), "deny": some(0.15)} for r in roles if rng.random() < 0.6]
    if rng.random() < 0.4:
        over.append({"id": MEMBER, "type": 1, "allow": some(0.1), "deny": some(0.1)})
    for o in over:      # Discord never stores a bit in both
        o["allow"] = str(int(o["allow"]) & ~int(o["deny"]))
    channel = {"id": "900000000000000301", "type": rng.choice([0, 0, 2]), "name": "c", "position": 0, "guild_id": GUILD, "permission_overwrites": over,
               "bitrate": 64000, "user_limit": 0}
    owner = MEMBER if rng.random() < 0.05 else OWNER
    member = {"id": MEMBER, "roles": mine, "joined_at": "2026-01-01T00:00:00+00:00", "deaf": False, "mute": False, "flags": 0}
    if rng.random() < 0.1:
        member["communication_disabled_until"] = "2100-01-01T00:00:00+00:00"
    return {"guild": {"id": GUILD, "name": "g", "owner_id": owner, "roles": roles}, "member": member, "channel": channel}


def with_discord_py(cases):
    import discord
    from discord.state import ConnectionState
    state = ConnectionState(dispatch=lambda *a: None, handlers={}, hooks={}, http=None, intents=discord.Intents.all())
    out = []
    for case in cases:
        guild = discord.Guild(data=dict(case["guild"], member_count=2), state=state)
        member = discord.Member(data=dict(case["member"], user={"id": MEMBER, "username": "x", "discriminator": "0", "avatar": None}), guild=guild, state=state)
        kind = discord.VoiceChannel if case["channel"]["type"] == 2 else discord.TextChannel
        channel = kind(state=state, guild=guild, data=case["channel"])
        out.append(channel.permissions_for(member).value)
    return discord.Permissions.VALID_FLAGS, out


def main():
    rng = random.Random(20261222)
    cases = [make_case(rng) for _ in range(2000)]
    ours = [P.compute(c["guild"], c["member"], c["channel"]) for c in cases]
    plain = [strip_implicit(c) for c in cases]
    flags, py = with_discord_py(cases)
    node = subprocess.run(["node", "-e", JS], input=json.dumps({"cases": cases}), capture_output=True, text=True)
    if node.returncode:
        print(node.stderr)
        return 1
    js = json.loads(node.stdout)
    bad = 0
    for name, value in list(flags.items()) + [(k, int(v)) for k, v in js["names"].items()]:
        try:
            if P.parse(name) != value:
                bad += 1
                print(f"name {name}: ours {P.parse(name)}, library {value}")
        except ValueError as exc:
            bad += 1
            print(f"name {name}: {exc}")
    # discord.js leaves out the implicit rules and timeouts, so it is compared before these steps.
    # discord.py hides permissions that do not exist in this kind of channel, those bits are not compared.
    letters = {p["name"]: p["channels"] for p in P.TABLE}
    for i, case in enumerate(cases):
        voice = case["channel"]["type"] == 2
        mask = sum(bit for n, bit in P.BITS.items() if not letters[n] or ("V" if voice else "T") in letters[n])
        if voice and not ours[i] & P.BITS["CONNECT"]:       # here discord.py keeps the text permissions, the docs do not
            mask = sum(bit for n, bit in P.BITS.items() if not letters[n]) | P.BITS["MANAGE_CHANNELS"] | P.BITS["MOVE_MEMBERS"]
        mask &= ~P.BITS["USE_EMBEDDED_ACTIVITIES"]          # a voice permission in discord.py, text and voice in the docs
        for lib, mine, theirs in (("discord.py", ours[i] & mask, py[i] & mask), ("discord.js", plain[i], int(js["cases"][i]))):
            if mine != theirs:
                bad += 1
                if bad < 12:
                    print(f"case {i} {lib}: only ours {P.names(mine & ~theirs)}, only theirs {P.names(theirs & ~mine)} type {case['channel']['type']}")
    print(f"{len(flags)} discord.py names, {len(js['names'])} discord.js names, {len(cases)} random servers: {bad} differences")
    return 1 if bad else 0


def strip_implicit(case):
    result = 0
    for step, _text, value in P.walk(case["guild"], case["member"], case["channel"]):
        if step not in ("implicit", "timeout"):
            result = value
    return result


if __name__ == "__main__":
    sys.exit(main())
