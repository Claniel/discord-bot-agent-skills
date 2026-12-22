// Registers the slash commands. Run it after you add or change a command: npm run deploy
import { REST, Routes } from 'discord.js';
import { commands } from './commands/index.js';

const { DISCORD_TOKEN, GUILD_ID } = process.env;
if (!DISCORD_TOKEN) {
  console.error('DISCORD_TOKEN is missing. Copy .env.example to .env and fill it in.');
  process.exit(1);
}

const rest = new REST().setToken(DISCORD_TOKEN);
const body = [...commands.values()].map((command) => command.data.toJSON());
const app = await rest.get(Routes.currentApplication());

// One PUT replaces the whole list, so removed commands disappear too.
const route = GUILD_ID ? Routes.applicationGuildCommands(app.id, GUILD_ID) : Routes.applicationCommands(app.id);
const done = await rest.put(route, { body });
console.log(`Registered ${done.length} command(s) ${GUILD_ID ? `in server ${GUILD_ID}` : 'for every server'}`);
