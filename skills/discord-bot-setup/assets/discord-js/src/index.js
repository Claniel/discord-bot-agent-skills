import { Client, Events, GatewayIntentBits, MessageFlags } from 'discord.js';
import { commands } from './commands/index.js';

const token = process.env.DISCORD_TOKEN;
if (!token) {
  console.error('DISCORD_TOKEN is missing. Copy .env.example to .env and fill it in.');
  process.exit(1);
}

// Slash commands, buttons and modals need no other intent. Add more only when you listen to their events.
const client = new Client({ intents: [GatewayIntentBits.Guilds] });

client.once(Events.ClientReady, (ready) => {
  console.log(`Online as ${ready.user.tag} in ${ready.guilds.cache.size} server(s)`);
});

// custom_id is "command:rest", so a button still finds its command after a restart.
function findHandler(interaction) {
  if (interaction.isChatInputCommand()) return commands.get(interaction.commandName)?.execute;
  if (interaction.isAutocomplete()) return commands.get(interaction.commandName)?.autocomplete;
  const command = commands.get(interaction.customId?.split(':')[0]);
  return interaction.isModalSubmit() ? command?.modal : command?.component;
}

client.on(Events.InteractionCreate, async (interaction) => {
  try {
    const handler = findHandler(interaction);
    if (!handler) throw new Error(`No handler for ${interaction.commandName ?? interaction.customId}`);
    await handler(interaction);
  } catch (error) {
    console.error(error);
    if (!interaction.isRepliable()) return;
    const answer = { content: 'Something went wrong. Please try again.', flags: MessageFlags.Ephemeral };
    const send = interaction.replied || interaction.deferred ? interaction.followUp(answer) : interaction.reply(answer);
    await send.catch(console.error);
  }
});

// Log out cleanly when Docker, systemd or Ctrl+C stops the bot.
for (const signal of ['SIGINT', 'SIGTERM']) {
  process.once(signal, async () => {
    await client.destroy();
    process.exit(0);
  });
}

await client.login(token);
