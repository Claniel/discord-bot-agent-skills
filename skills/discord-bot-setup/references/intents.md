# Gateway intents

The machine readable list with every event is in `scripts/intents.json`, generated from
the official docs. This page has what you need to decide.

## Names

| Documented | discord.js `GatewayIntentBits.` | discord.py `intents.` | Main events |
|---|---|---|---|
| `GUILDS` | `Guilds` | `guilds` | servers, channels, roles, threads |
| `GUILD_MEMBERS` (privileged) | `GuildMembers` | `members` | member joins, leaves, changes |
| `GUILD_MODERATION` | `GuildModeration` | `moderation` | bans, audit log entries |
| `GUILD_EXPRESSIONS` | `GuildExpressions` | `expressions` | emojis, stickers, soundboard |
| `GUILD_INVITES` | `GuildInvites` | `invites` | invites |
| `GUILD_VOICE_STATES` | `GuildVoiceStates` | `voice_states` | who is in which voice channel |
| `GUILD_PRESENCES` (privileged) | `GuildPresences` | `presences` | online status, activities |
| `GUILD_MESSAGES` | `GuildMessages` | `guild_messages` | messages in servers |
| `GUILD_MESSAGE_REACTIONS` | `GuildMessageReactions` | `guild_reactions` | reactions |
| `DIRECT_MESSAGES` | `DirectMessages` | `dm_messages` | messages to the bot |
| `MESSAGE_CONTENT` (privileged) | `MessageContent` | `message_content` | no events, fills the text of messages |
| `GUILD_SCHEDULED_EVENTS` | `GuildScheduledEvents` | `guild_scheduled_events` | server events |

discord.py: `discord.Intents.default()` is everything except the three privileged ones.
`discord.Intents.none()` plus single attributes is the smallest choice.

## What works without a privileged intent

Without `MESSAGE_CONTENT` the bot still gets the full text of:

* messages it sent itself, and direct messages to it,
* messages that mention it,
* replies to its messages that ping it,
* the message a user picks with a message context menu command.

Without `GUILD_MEMBERS` it can still fetch one member by id, and interactions always
contain the member who used the command, with roles and permissions.

## When Discord wants a review

Below 10,000 users the switch in the Developer Portal is enough. From 10,000 users on the
app has to apply for each privileged intent, explain the use, and apply again every year.
(Until June 2026 the limit was counted in servers. Older texts still say 100 servers.)
Reviewers ask why a slash command is not enough, so plan without privileged intents if you can.

## Channels the bot cannot see

Since November 2026 channels without View Channel arrive with the name `___hidden___` and a
flag, and are left out of the REST channel list. If a bot suddenly prints `___hidden___`, it
reads a channel it has no access to. In discord.py this also happens with a channel option of
type `discord.TextChannel`, because the library looks the channel up in its cache. Take
`app_commands.AppCommandChannel` instead, it has the name from the command itself.
