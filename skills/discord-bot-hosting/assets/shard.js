// Start this file instead of src/index.js when the bot gets near 2,500 servers: node src/shard.js
import { fileURLToPath } from 'node:url';
import { ShardingManager } from 'discord.js';

const manager = new ShardingManager(fileURLToPath(new URL('./index.js', import.meta.url)), {
  token: process.env.DISCORD_TOKEN,
  totalShards: 'auto', // Discord recommends a number, about one shard per 1,000 servers
});

manager.on('shardCreate', (shard) => {
  console.log(`Shard ${shard.id} started`);
  shard.on('death', () => manager.respawn && console.error(`Shard ${shard.id} died, it is started again`));
});

for (const signal of ['SIGINT', 'SIGTERM']) {
  process.once(signal, () => {
    manager.respawn = false;
    for (const shard of manager.shards.values()) shard.kill();
    process.exit(0);
  });
}

await manager.spawn();
