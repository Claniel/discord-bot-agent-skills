// The bot of the picture in the README, after the fix: defer first, then the slow work.
const { Client, Events, GatewayIntentBits, SlashCommandBuilder } = require('discord.js');

const client = new Client({ intents: [GatewayIntentBits.Guilds] });
const weather = new SlashCommandBuilder().setName('weather').setDescription('Weather report')
  .addStringOption((option) => option.setName('city').setDescription('Where').setRequired(true));

// Stands for a slow weather service.
const askService = (city) => new Promise((done) => { setTimeout(done, 4000, `${city}: 7 °C, light rain`); });

client.once(Events.ClientReady, () => client.application.commands.set([weather]));

client.on(Events.InteractionCreate, async (interaction) => {
  await interaction.deferReply();
  const report = await askService(interaction.options.getString('city'));
  await interaction.editReply(report);
});

client.login(process.env.DISCORD_TOKEN);
