// Uses as many features of the API as possible, to test the fake Discord with the real library.
// tests/bots/features.py does the same with discord.py, both have to pass tests/e2e/features.scenario.
const {
  ActionRowBuilder, AttachmentBuilder, ButtonBuilder, ButtonStyle, ChannelSelectMenuBuilder, CheckboxBuilder, Client, ContainerBuilder,
  ContextMenuCommandBuilder, EmbedBuilder, Events, FileUploadBuilder, GatewayIntentBits, LabelBuilder, MessageFlags, ModalBuilder,
  PermissionFlagsBits, RadioGroupBuilder, RoleSelectMenuBuilder, SectionBuilder, SlashCommandBuilder, StringSelectMenuBuilder,
  TextDisplayBuilder, TextInputBuilder, TextInputStyle, UserSelectMenuBuilder, ApplicationCommandType,
} = require('discord.js');

const I = GatewayIntentBits;
const client = new Client({ intents: [I.Guilds, I.GuildMessages, I.MessageContent, I.GuildMembers, I.GuildMessageReactions] });
const row = (...parts) => new ActionRowBuilder().addComponents(...parts);
const slash = (name) => new SlashCommandBuilder().setName(name).setDescription(name);

const definitions = [
  slash('options').addStringOption((o) => o.setName('text').setDescription('t').setRequired(true).setMaxLength(10))
    .addIntegerOption((o) => o.setName('number').setDescription('n').setMinValue(1).setMaxValue(5))
    .addBooleanOption((o) => o.setName('flag').setDescription('f'))
    .addStringOption((o) => o.setName('color').setDescription('c').addChoices({ name: 'Red', value: 'r' }, { name: 'Blue', value: 'b' })),
  slash('things').addUserOption((o) => o.setName('user').setDescription('u').setRequired(true))
    .addChannelOption((o) => o.setName('channel').setDescription('c').setRequired(true))
    .addRoleOption((o) => o.setName('role').setDescription('r').setRequired(true))
    .addAttachmentOption((o) => o.setName('file').setDescription('f').setRequired(true)),
  slash('config').addSubcommand((s) => s.setName('show').setDescription('s'))
    .addSubcommandGroup((g) => g.setName('log').setDescription('l').addSubcommand((s) => s.setName('set').setDescription('s')
      .addChannelOption((o) => o.setName('channel').setDescription('c').setRequired(true)))),
  slash('selects'), slash('v2'), slash('form'), slash('embed'), slash('follow'), slash('send'),
  slash('mod').setDefaultMemberPermissions(PermissionFlagsBits.ModerateMembers)
    .addStringOption((o) => o.setName('do').setDescription('d').setRequired(true))
    .addUserOption((o) => o.setName('user').setDescription('u').setRequired(true)),
  new ContextMenuCommandBuilder().setName('Who is this').setType(ApplicationCommandType.User),
  new ContextMenuCommandBuilder().setName('Count letters').setType(ApplicationCommandType.Message),
];

const run = {
  options: (i) => i.reply(`text=${i.options.getString('text')} number=${i.options.getInteger('number')} flag=${i.options.getBoolean('flag')} color=${i.options.getString('color')}`),
  things: (i) => i.reply(`${i.options.getMember('user').displayName} ${i.options.getChannel('channel').name} ${i.options.getRole('role').name} ${i.options.getAttachment('file').name}`),
  config: (i) => i.reply(i.options.getSubcommandGroup() ? `log goes to ${i.options.getChannel('channel').name}` : 'config is empty'),
  selects: (i) => i.reply({ content: 'choose', components: [
    row(new StringSelectMenuBuilder().setCustomId('pet').setPlaceholder('Pet').setMaxValues(2).addOptions({ label: 'Cat', value: 'c' }, { label: 'Dog', value: 'd' })),
    row(new UserSelectMenuBuilder().setCustomId('users').setPlaceholder('User')),
    row(new RoleSelectMenuBuilder().setCustomId('roles').setPlaceholder('Role')),
    row(new ChannelSelectMenuBuilder().setCustomId('channels').setPlaceholder('Channel')),
    row(new ButtonBuilder().setCustomId('off').setLabel('Off').setStyle(ButtonStyle.Secondary).setDisabled(true),
      new ButtonBuilder().setURL('https://example.com').setLabel('Site').setStyle(ButtonStyle.Link)),
  ] }),
  v2: (i) => i.reply({ flags: MessageFlags.IsComponentsV2, components: [new ContainerBuilder().setAccentColor(0x55ddaa)
    .addTextDisplayComponents(new TextDisplayBuilder().setContent('# Shop'))
    .addSectionComponents(new SectionBuilder().addTextDisplayComponents(new TextDisplayBuilder().setContent('One apple'))
      .setButtonAccessory(new ButtonBuilder().setCustomId('buy').setLabel('Buy').setStyle(ButtonStyle.Success)))] }),
  form: (i) => i.showModal(new ModalBuilder().setCustomId('form').setTitle('Sign up').addLabelComponents(
    new LabelBuilder().setLabel('Name').setTextInputComponent(new TextInputBuilder().setCustomId('name').setStyle(TextInputStyle.Short).setMinLength(2)),
    new LabelBuilder().setLabel('Team').setRadioGroupComponent(new RadioGroupBuilder().setCustomId('team').addOptions({ label: 'Red', value: 'r' }, { label: 'Blue', value: 'b' })),
    new LabelBuilder().setLabel('Friend').setUserSelectMenuComponent(new UserSelectMenuBuilder().setCustomId('friend').setRequired(false)),
    new LabelBuilder().setLabel('Rules').setCheckboxComponent(new CheckboxBuilder().setCustomId('rules')),
    new LabelBuilder().setLabel('Picture').setFileUploadComponent(new FileUploadBuilder().setCustomId('picture').setRequired(false)),
  )),
  embed: (i) => i.reply({ embeds: [new EmbedBuilder().setTitle('Report').addFields({ name: 'Cats', value: '7' })], files: [new AttachmentBuilder(Buffer.from('hello'), { name: 'report.txt' })] }),
  follow: async (i) => {
    await i.deferReply({ flags: MessageFlags.Ephemeral });
    await i.editReply('working');
    await i.followUp({ content: 'done', flags: MessageFlags.Ephemeral });
    const shown = await i.fetchReply();
    await i.editReply(`${shown.content}, finished`);
  },
  send: async (i) => {
    await i.reply('sending');
    const message = await i.channel.send('hello channel');
    await message.react('👍');
    await message.edit('hello again');
    const thread = await message.startThread({ name: 'Talk' });
    await thread.send('first');
    await message.delete();
    const response = await i.fetchReply();
    await i.user.send(`copy of ${response.content}`);
  },
  mod: async (i) => {
    const member = i.options.getMember('user');
    const what = i.options.getString('do');
    try {
      if (what === 'timeout') await member.timeout(60_000, 'test');
      if (what === 'role') await member.roles.add('900000000000000401');
      if (what === 'admin') await member.roles.add('900000000000000403');
      if (what === 'kick') await member.kick();
      await i.reply(`${what} done`);
    } catch (error) {
      await i.reply(`cannot do that: ${error.code}`);
    }
  },
  'Who is this': (i) => i.reply(`That is ${i.targetUser.displayName}`),
  'Count letters': (i) => i.reply(`${i.targetMessage.content.length} letters`),
};

client.on(Events.InteractionCreate, async (i) => {
  if (i.isCommand()) return run[i.commandName](i);
  if (i.isButton()) return i.deferUpdate().then(() => i.followUp('bought'));
  if (i.isStringSelectMenu()) return i.update({ content: `pets ${i.values.join('+')}`, components: [] });
  if (i.isUserSelectMenu()) return i.reply(`user ${i.members.first().displayName}`);
  if (i.isRoleSelectMenu()) return i.reply(`role ${i.roles.first().name}`);
  if (i.isChannelSelectMenu()) return i.reply(`channel ${i.channels.first().name}`);
  const f = i.fields;
  return i.reply(`${f.getTextInputValue('name')} in ${f.getRadioGroup('team')} with ${f.getSelectedUsers('friend')?.first()?.displayName ?? 'nobody'}, rules ${f.getCheckbox('rules')}, files ${f.getUploadedFiles('picture')?.size ?? 0}`);
});
client.on(Events.MessageCreate, async (m) => {
  if (m.author.bot) return;
  if (m.content === '!ping') await m.reply('pong');
});
client.on(Events.GuildMemberAdd, (member) => member.guild.systemChannel.send(`Welcome ${member.displayName}`));
client.on(Events.MessageReactionAdd, (reaction, user) => reaction.message.channel.send(`${user.displayName} likes it ${reaction.emoji.name}`));
client.once(Events.ClientReady, async () => { await client.application.commands.set(definitions); });
client.login();
