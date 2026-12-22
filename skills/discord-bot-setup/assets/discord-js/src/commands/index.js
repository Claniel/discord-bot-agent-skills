import { Collection } from 'discord.js';
import * as docs from './docs.js';
import * as feedback from './feedback.js';
import * as ping from './ping.js';

// Add new command files here.
export const commands = new Collection([docs, feedback, ping].map((command) => [command.data.name, command]));
