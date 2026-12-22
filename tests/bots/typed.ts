// A bot in TypeScript, started without a build step.
import { ButtonBuilder, ButtonStyle, ActionRowBuilder, Client, Events, GatewayIntentBits, SlashCommandBuilder } from 'discord.js';
import type { Interaction } from 'discord.js';

const client: Client = new Client({ intents: [GatewayIntentBits.Guilds] });
const hello = new SlashCommandBuilder().setName('hello').setDescription('Say hello')
  .addStringOption((option) => option.setName('name').setDescription('Who').setRequired(true));

client.once(Events.ClientReady, async (ready: Client<true>) => { await ready.application.commands.set([hello]); });

client.on(Events.InteractionCreate, async (interaction: Interaction) => {
  if (interaction.isButton()) await interaction.update({ content: `${interaction.user.displayName} waves` });
  if (!interaction.isChatInputCommand()) return;
  const wave = new ButtonBuilder().setCustomId('wave').setLabel('Wave').setStyle(ButtonStyle.Primary);
  await interaction.reply({
    content: `Hello ${interaction.options.getString('name', true)}`,
    components: [new ActionRowBuilder<ButtonBuilder>().addComponents(wave)],
  });
});

void client.login(process.env.DISCORD_TOKEN);
