// A /timeout command for the discord.js template: copy to src/commands/timeout.js and add it to src/commands/index.js.
// Shows typed options with limits, choices, default permissions and the checks a moderation command needs.
import { InteractionContextType, MessageFlags, PermissionFlagsBits, SlashCommandBuilder } from 'discord.js';

export const data = new SlashCommandBuilder()
  .setName('timeout')
  .setDescription('Stop a member from writing for a while')
  .addUserOption((option) => option.setName('member').setDescription('Who').setRequired(true))
  .addIntegerOption((option) =>
    option.setName('minutes').setDescription('How long').setRequired(true)
      .addChoices({ name: '10 minutes', value: 10 }, { name: '1 hour', value: 60 }, { name: '1 day', value: 1440 }))
  .addStringOption((option) => option.setName('reason').setDescription('Shown in the audit log').setMaxLength(300))
  // Hides the command from everybody else. Server admins can change it in Server Settings > Integrations.
  .setDefaultMemberPermissions(PermissionFlagsBits.ModerateMembers)
  .setContexts(InteractionContextType.Guild);

export async function execute(interaction) {
  const member = interaction.options.getMember('member'); // null when the user has left
  const minutes = interaction.options.getInteger('minutes');
  const reason = interaction.options.getString('reason') ?? 'no reason given';
  const refuse = (content) => interaction.reply({ content, flags: MessageFlags.Ephemeral });

  if (!member) return refuse('This user is not in the server.');
  if (member.id === interaction.user.id) return refuse('You cannot time out yourself.');
  // The bot acts with its own permissions, so check that the user is above the target too.
  const mayAct = interaction.user.id === interaction.guild.ownerId || interaction.member.roles.highest.comparePositionTo(member.roles.highest) > 0;
  if (!mayAct) return refuse('This member has the same role as you or a higher one.');
  if (!member.moderatable) return refuse('I cannot do that. My role must be above theirs and needs Timeout Members.');

  await member.timeout(minutes * 60_000, `${reason} (by ${interaction.user.username})`);
  return interaction.reply({ content: `${member} cannot write for ${minutes} minutes.`, allowedMentions: { parse: [] } });
}
