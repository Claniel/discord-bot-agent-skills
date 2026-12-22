---
name: discord-permissions
description: Calculate Discord permissions and find out why a bot gets "Missing Permissions" (50013) or "Missing Access" (50001). Turns permission names into the number and back, builds an invite link with the least permissions, walks step by step through roles and channel overwrites, and checks the role order for ban, kick, timeout, nicknames and giving roles. Knows the names of discord.js, discord.py, the API and the Discord app. Use for permission integers, invite links, role hierarchy questions, private channels, "my bot has Administrator but still cannot ban", or default permissions of slash commands.
license: MIT
compatibility: Python 3.9+ (standard library only).
metadata:
  tested-with: Compared with discord.js 14.28 and discord.py 2.7 on 2000 random servers in CI
---

# Discord permissions

## Numbers and names

```bash
python3 scripts/permissions.py number BAN_MEMBERS "Send Messages" ViewChannel
python3 scripts/permissions.py names 1099511630854
python3 scripts/permissions.py invite 123456789012345678 SEND_MESSAGES EMBED_LINKS
```

Names can be written like in the API, discord.js, discord.py or the Discord app. Do not calculate the numbers
yourself: they have more than 32 bits, and JavaScript numbers with `|` cut them off. Use `BigInt` or the
bit field classes, and send permissions as strings.

## Why is a permission missing?

Write what you know into a file, see [assets/example.json](assets/example.json), then:

```bash
python3 scripts/permissions.py why example.json SEND_MESSAGES
python3 scripts/permissions.py can example.json ban
```

```text
SEND_MESSAGES: MISSING
  yes  @everyone role: gives it
  yes  role Helper Bot
  no   channel overwrite for @everyone: takes it away
  Fix: Edit the channel permissions: channel overwrite for @everyone takes SEND_MESSAGES away. Allow it there for the bot's role.
```

`guild`, `member` and `channel` have the same fields as in the API, permissions may be numbers or lists of names.
How to get the data out of a running bot: [references/situation.md](references/situation.md).

## The rules

1. The server **owner** can do everything. A role with `ADMINISTRATOR` too, and it ignores all channel overwrites.
2. Otherwise: add up the permissions of `@everyone` and all roles of the member.
3. In a channel, apply the overwrites: first `@everyone`, then all roles together (denies first, then allows), then
   the member. Among roles **an allow wins over a deny, the order of the roles does not matter**.
4. Without View Channel nothing works in that channel. Without Send Messages also no embeds, files and @everyone.
   In voice channels nothing works without Connect.
5. In threads Send Messages in Threads counts, not Send Messages.
6. A timed out member keeps only View Channel and Read Message History.

**Role order** is separate, and it counts even with `ADMINISTRATOR`:

* Ban, kick, timeout, nickname: only for members whose highest role is **below** the bot's highest role.
* Give, take or edit a role: only roles below the bot's highest role. Roles of other bots cannot be given at all.
* The owner can never be the target. Admins cannot be timed out.
* The fix is always in Server Settings > Roles: drag the bot's role higher. A bot cannot move itself up.

## 50013 step by step

1. Which call failed, and which permission does it need? The error doctor shows the line in the code.
2. Is the target a member or a role? Check the order with `can`.
3. Is it about a channel? Check with `why` and include the channel. Categories count only if the channel is synced.
4. Is it about 2FA? On servers that require it for moderators, the **owner of the bot** needs 2FA on their account.
5. Tell the user which switch to change. Do not suggest `ADMINISTRATOR` as a fix: it does not help against the role
   order, and it makes a leaked token far more dangerous.

## Checks in code

```js
interaction.appPermissions.has(PermissionFlagsBits.SendMessages); // the bot, in this channel
member.bannable; member.kickable; member.moderatable; member.manageable; // with role order
```

```python
interaction.app_permissions.send_messages              # the bot, in this channel
guild.me.top_role > member.top_role                    # role order
```

A command also has to check the **user** against the target. Otherwise a moderator can ban a higher moderator
through the bot. `/timeout` in `discord-slash-commands` shows it.
