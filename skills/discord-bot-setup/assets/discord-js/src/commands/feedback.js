import {
  LabelBuilder, MessageFlags, ModalBuilder, SlashCommandBuilder, StringSelectMenuBuilder, TextInputBuilder, TextInputStyle,
} from 'discord.js';

export const data = new SlashCommandBuilder().setName('feedback').setDescription('Send feedback with a form');

// A modal must be the first answer, you cannot defer before it.
export const execute = (interaction) =>
  interaction.showModal(
    new ModalBuilder()
      .setCustomId('feedback:form')
      .setTitle('Your feedback')
      .addLabelComponents(
        new LabelBuilder().setLabel('Topic').setStringSelectMenuComponent(
          new StringSelectMenuBuilder().setCustomId('topic').addOptions(
            { label: 'Bug', value: 'bug' },
            { label: 'Idea', value: 'idea' },
          ),
        ),
        new LabelBuilder()
          .setLabel('Message')
          .setDescription('What should we know?')
          .setTextInputComponent(
            new TextInputBuilder().setCustomId('message').setStyle(TextInputStyle.Paragraph).setMaxLength(1000),
          ),
      ),
  );

export async function modal(interaction) {
  const [topic] = interaction.fields.getStringSelectValues('topic');
  const message = interaction.fields.getTextInputValue('message');
  console.log(`feedback (${topic}) from ${interaction.user.id}, ${message.length} characters`);
  await interaction.reply({ content: `Thank you! Saved as ${topic}.`, flags: MessageFlags.Ephemeral });
}
