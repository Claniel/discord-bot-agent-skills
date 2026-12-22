import { ActionRowBuilder, ButtonBuilder, ButtonStyle, SlashCommandBuilder } from 'discord.js';

export const data = new SlashCommandBuilder().setName('ping').setDescription('Check that the bot answers');

const answer = (count) => ({
  content: count === 1 ? 'Pong!' : `Pong number ${count}!`,
  components: [
    new ActionRowBuilder().addComponents(
      new ButtonBuilder().setCustomId(`ping:${count + 1}`).setLabel('Again').setStyle(ButtonStyle.Primary),
    ),
  ],
});

export const execute = (interaction) => interaction.reply(answer(1));

// Button: the count travels in the custom_id, so nothing is lost when the bot restarts.
export const component = (interaction) => interaction.update(answer(Number(interaction.customId.split(':')[1])));
