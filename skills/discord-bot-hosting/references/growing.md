# When the bot grows

## Sharding

* The shard of a server is `(guild_id >> 22) % number_of_shards`. Direct messages arrive on shard 0.
* `GET /gateway/bot` recommends a number, `totalShards: 'auto'` and `AutoShardedBot` use it. Shards start one after
  the other, 5 seconds apart, so 20 shards need almost two minutes.
* discord.js: variables are not shared between shards. Use a database or Redis for anything that belongs to all
  servers. Run timers (daily messages, backups) only on one shard: `if (client.shard?.ids.includes(0))`.
* Interactions arrive on the shard of their server. Commands are registered once, not per shard.
* Test it without 2,500 servers: `fake_discord.py run --shards 2 --do "/ping" -- node src/shard.js`.
* From 150,000 servers on Discord sets the number of shards, and it has to be a multiple of a given value.

## Memory

* Turn off intents you do not use, most of all presences and members.
* discord.js: `makeCache: Options.cacheWithLimits({ MessageManager: 50 })` and sweepers.
* discord.py: `member_cache_flags=discord.MemberCacheFlags.none()`, `max_messages=None`, `chunk_guilds_at_startup=False`.

## Rate limits

* 50 requests per second for the whole bot, over all shards. Interaction answers do not count.
* 120 gateway events per minute and connection, presence updates count.
* Send less: one message with 10 embeds instead of 10 messages, edit instead of delete and send.

## Verification and intents

An app must be verified before it can join more than 100 servers. That is separate from privileged intents, which
need an approval from 10,000 users on. Both are in the Developer Portal, and the owner has to do them. Start early.

## Monitoring

* Log one line when the bot is ready, on every reconnect and on every error.
* Alert when the process is gone and also when nobody could use it: `client.ws.ping` or `bot.latency` over some seconds, no
  heartbeat for a minute.
* Keep logs small: rotate them, and do not log message texts.
