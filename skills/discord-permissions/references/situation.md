# The situation file

| Key | Needed for | Content |
|---|---|---|
| `guild` | always | `id`, `owner_id`, `roles` with `id`, `name`, `position`, `permissions`, `managed` |
| `member` | always | the one who acts, usually the bot: `id`, `roles`, `communication_disabled_until` |
| `channel` | `why` in a channel | `type`, `permission_overwrites` with `id`, `type` (0 role, 1 member), `allow`, `deny` |
| `target` | `can ban`, `kick`, `timeout`, `nickname` | a member |
| `role` | `can give-role`, `edit-role` | a role id from the list |

The role with the same id as the server is `@everyone`. Permissions can be a number, a string with a number, or
a list of names. For a thread take the overwrites of the parent channel and `type` 11.

## From a running bot

Add this to a command for the owner, run it once, and remove it again. It writes no names of members and no messages.

discord.js:

```js
const { guild, channel } = interaction;
const pick = (member) => ({ id: member.id, roles: [...member.roles.cache.keys()].filter((id) => id !== guild.id) });
const parent = channel.isThread() ? channel.parent : channel;
await writeFile('situation.json', JSON.stringify({
  guild: { id: guild.id, owner_id: guild.ownerId, roles: guild.roles.cache.map((r) => ({
    id: r.id, name: r.name, position: r.rawPosition, managed: r.managed, permissions: r.permissions.bitfield.toString() })) },
  member: pick(await guild.members.fetchMe()),
  channel: { type: channel.type, permission_overwrites: parent.permissionOverwrites.cache.map((o) => ({
    id: o.id, type: o.type, allow: o.allow.bitfield.toString(), deny: o.deny.bitfield.toString() })) },
}));
```

discord.py:

```python
guild, channel = interaction.guild, interaction.channel
parent = getattr(channel, "parent", None) or channel
situation = {
    "guild": {"id": str(guild.id), "owner_id": str(guild.owner_id), "roles": [
        {"id": str(r.id), "name": r.name, "position": r.position, "managed": r.managed, "permissions": str(r.permissions.value)} for r in guild.roles]},
    "member": {"id": str(guild.me.id), "roles": [str(r.id) for r in guild.me.roles[1:]]},
    "channel": {"type": channel.type.value, "permission_overwrites": [
        {"id": str(target.id), "type": 0 if isinstance(target, discord.Role) else 1, "allow": str(o.pair()[0].value), "deny": str(o.pair()[1].value)}
        for target, o in parent.overwrites.items()]},
}
Path("situation.json").write_text(json.dumps(situation))
```

## By hand

Ask the user for Server Settings > Roles (the order and the switches of the bot's role) and for the channel's
Edit Channel > Permissions. Three things are enough most of the time: is the bot's role above the target, is there a red
cross in the channel, is there a red cross for `@everyone`.
