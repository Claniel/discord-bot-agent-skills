import { SlashCommandBuilder } from 'discord.js';

const pages = new Map([
  ['Intents', 'https://discord.com/developers/docs/events/gateway#gateway-intents'],
  ['Permissions', 'https://discord.com/developers/docs/topics/permissions'],
  ['Rate limits', 'https://discord.com/developers/docs/topics/rate-limits'],
  ['Slash commands', 'https://discord.com/developers/docs/interactions/application-commands'],
]);

export const data = new SlashCommandBuilder()
  .setName('docs')
  .setDescription('Find a page in the Discord developer docs')
  .addStringOption((option) => option.setName('page').setDescription('Start typing').setRequired(true).setAutocomplete(true));

export async function autocomplete(interaction) {
  const typed = interaction.options.getFocused().toLowerCase();
  const found = [...pages.keys()].filter((name) => name.toLowerCase().includes(typed));
  await interaction.respond(found.slice(0, 25).map((name) => ({ name, value: name }))); // 25 is the limit
}

export async function execute(interaction) {
  // Answer within 3 seconds or defer. Deferring gives you 15 minutes for slow work.
  await interaction.deferReply();
  const page = interaction.options.getString('page'); // autocomplete is only a suggestion, users can send anything
  await interaction.editReply({ content: pages.get(page) ?? 'I do not know that page.' });
}
