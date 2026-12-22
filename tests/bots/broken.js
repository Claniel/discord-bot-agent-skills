// One small bot per classic mistake. Pick one with BUG=name. Used by the tests and to record the error doctor fixtures.
const {
  ActionRowBuilder, ButtonBuilder, ButtonStyle, Client, EmbedBuilder, GatewayIntentBits, ModalBuilder, REST, Routes, SlashCommandBuilder,
} = require('discord.js');

const bug = process.env.BUG;
if (bug === 'notoken') delete process.env.DISCORD_TOKEN; // login() without a token reads this variable
const sleep = (ms) => new Promise((done) => { setTimeout(done, ms); });
const intents = [GatewayIntentBits.Guilds];
if (bug === 'privileged') intents.push(GatewayIntentBits.MessageContent);

const bugs = {
  // answers after the 3 seconds are over
  late: async (i) => { await sleep(3300); await i.reply('too late'); },
  // two bot processes or two handlers answer the same interaction, seen as a raw API error
  twice: async (i) => {
    await i.reply('first');
    await i.client.rest.post(Routes.interactionCallback(i.id, i.token), { body: { type: 4, data: { content: 'second' } }, auth: false });
  },
  replied: async (i) => { await i.reply('first'); await i.reply('second'); },
  notreplied: async (i) => { await i.editReply('nothing to edit'); },
  forbidden: async (i) => { await i.guild.members.ban('900000000000000202'); },
  access: async (i) => { await i.client.rest.post(Routes.channelMessages('900000000000000302'), { body: { content: 'hello staff' } }); },
  body: async (i) => {
    await i.client.rest.post(Routes.interactionCallback(i.id, i.token), {
      body: { type: 4, data: { embeds: [{ title: 'x'.repeat(300), fields: [{ name: '', value: 'empty name' }] }] } }, auth: false,
    });
  },
  builder: async (i) => { await i.reply({ embeds: [new EmbedBuilder().setTitle('x'.repeat(300))] }); },
  customid: async (i) => {
    const button = () => new ButtonBuilder().setCustomId('same').setLabel('Same').setStyle(ButtonStyle.Primary);
    await i.reply({ content: 'two', components: [new ActionRowBuilder().addComponents(button(), button())] });
  },
  empty: async (i) => { await i.reply({ content: '' }); },
  modal: async (i) => { await i.deferReply(); await i.showModal(new ModalBuilder().setCustomId('m').setTitle('Late form')); },
  silent: async () => {},
};

const client = new Client(bug === 'nointents' ? {} : { intents });
client.once(bug === 'ready' ? 'ready' : 'clientReady', () => console.log('online'));
client.on('interactionCreate', (interaction) => bugs[bug]?.(interaction));

(async () => {
  const token = process.env.DISCORD_TOKEN;
  if (token && !['badtoken', 'nocommand', 'privileged'].includes(bug)) {
    const rest = new REST().setToken(token);
    await rest.put(Routes.applicationGuildCommands(process.env.CLIENT_ID, process.env.GUILD_ID), {
      body: [new SlashCommandBuilder().setName('go').setDescription('Do it').toJSON()],
    });
  }
  await client.login(token);
})();
