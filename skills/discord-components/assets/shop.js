// A small shop with Components V2 for the discord.js template: copy to src/commands/shop.js and add it to src/commands/index.js.
import {
  ActionRowBuilder, ButtonBuilder, ButtonStyle, ContainerBuilder, MessageFlags, SectionBuilder, SeparatorBuilder,
  SlashCommandBuilder, StringSelectMenuBuilder, TextDisplayBuilder,
} from 'discord.js';

const items = { apple: { label: 'Apple', price: 3 }, bread: { label: 'Bread', price: 5 }, cake: { label: 'Cake', price: 12 } };

export const data = new SlashCommandBuilder().setName('shop').setDescription('Open the shop');

// Everything the next click needs is in the custom_ids: shop:action:item:amount
function page(id, amount) {
  const item = items[id];
  const text = (content) => new TextDisplayBuilder().setContent(content);
  const button = (action, label, style) => new ButtonBuilder().setCustomId(`shop:${action}:${id}:${amount}`).setLabel(label).setStyle(style);
  return {
    // No "content" and no "embeds" next to this flag, all text goes into Text Displays.
    flags: MessageFlags.IsComponentsV2,
    components: [
      new ContainerBuilder()
        .setAccentColor(0x3fb68b)
        .addTextDisplayComponents(text('## Shop'))
        .addSectionComponents(
          new SectionBuilder()
            .addTextDisplayComponents(text(`**${item.label}**`), text(`${amount} for ${amount * item.price} coins`))
            .setButtonAccessory(button('buy', 'Buy', ButtonStyle.Success)),
        )
        .addSeparatorComponents(new SeparatorBuilder())
        .addActionRowComponents(
          new ActionRowBuilder().addComponents(
            new StringSelectMenuBuilder()
              .setCustomId('shop:pick')
              .setPlaceholder('Choose something')
              .addOptions(Object.entries(items).map(([value, { label, price }]) => ({ label, value, description: `${price} coins`, default: value === id }))),
          ),
        )
        .addActionRowComponents(
          new ActionRowBuilder().addComponents(
            button('less', 'Less', ButtonStyle.Secondary).setDisabled(amount <= 1),
            button('more', 'More', ButtonStyle.Secondary).setDisabled(amount >= 10),
          ),
        ),
    ],
  };
}

export const execute = (interaction) => interaction.reply(page('apple', 1));

export async function component(interaction) {
  const [, action, id, amount] = interaction.customId.split(':');
  if (action === 'pick') return interaction.update(page(interaction.values[0], 1));
  if (action === 'buy') {
    return interaction.reply({ content: `You bought ${amount} ${items[id].label.toLowerCase()}.`, flags: MessageFlags.Ephemeral });
  }
  return interaction.update(page(id, Number(amount) + (action === 'more' ? 1 : -1)));
}
