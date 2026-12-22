// A /play command for the discord.js template: copy to src/commands/play.js and add it to src/commands/index.js.
// Needs: npm install @discordjs/voice, FFmpeg, and GatewayIntentBits.GuildVoiceStates in src/index.js.
import { createReadStream } from 'node:fs';
import { stat } from 'node:fs/promises';
import { basename, extname, join } from 'node:path';
import {
  AudioPlayerStatus, createAudioPlayer, createAudioResource, entersState, joinVoiceChannel, StreamType, VoiceConnectionStatus,
} from '@discordjs/voice';
import { MessageFlags, SlashCommandBuilder } from 'discord.js';

const folder = process.env.SOUNDS_DIR ?? 'sounds';

export const data = new SlashCommandBuilder()
  .setName('play')
  .setDescription('Play a sound file in your voice channel')
  .addStringOption((option) => option.setName('file').setDescription('Name of a file in the sounds folder').setRequired(true));

// Ogg files with Opus inside go to Discord as they are. Everything else runs through FFmpeg.
export const makeResource = (file) =>
  extname(file) === '.ogg' || extname(file) === '.opus'
    ? createAudioResource(createReadStream(file), { inputType: StreamType.OggOpus })
    : createAudioResource(file);

export async function execute(interaction) {
  const channel = interaction.member.voice.channel;
  if (!channel) return interaction.reply({ content: 'Join a voice channel first.', flags: MessageFlags.Ephemeral });
  const file = join(folder, basename(interaction.options.getString('file'))); // basename: no ../ tricks
  if (!(await stat(file).catch(() => null))?.isFile()) {
    return interaction.reply({ content: 'I do not have that file.', flags: MessageFlags.Ephemeral });
  }

  await interaction.deferReply();
  const connection = joinVoiceChannel({ channelId: channel.id, guildId: channel.guildId, adapterCreator: channel.guild.voiceAdapterCreator });
  try {
    await entersState(connection, VoiceConnectionStatus.Ready, 20_000);
  } catch {
    connection.destroy();
    return interaction.editReply('I could not connect. Is outgoing UDP blocked, or do I lack the Connect permission?');
  }

  const player = createAudioPlayer();
  connection.subscribe(player);
  player.play(makeResource(file));
  player.on('error', (error) => console.error('Player:', error.message));
  player.once(AudioPlayerStatus.Idle, () => connection.destroy()); // leave when the sound is over
  return interaction.editReply(`Playing ${basename(file)}`);
}
