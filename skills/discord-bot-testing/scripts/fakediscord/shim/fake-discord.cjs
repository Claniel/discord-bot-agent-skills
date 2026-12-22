// Loaded by Node.js before the bot, through NODE_OPTIONS=--require.
//
// Points discord.js (@discordjs/rest) at the fake Discord and blocks the real
// one, so the bot under test needs no change and a real token can never leave
// this computer. Does nothing when FAKE_DISCORD_API is not set.
'use strict';

const api = process.env.FAKE_DISCORD_API;

if (api) {
  const Module = require('node:module');
  const dns = require('node:dns');
  const fs = require('node:fs');
  const path = require('node:path');
  const { pathToFileURL } = require('node:url');

  const patch = (rest) => {
    if (rest?.DefaultRestOptions) rest.DefaultRestOptions.api = api;
  };

  // Helpers like the ShardingManager call fetch with the fixed address of the real API.
  const redirect = (fetch) => (input, options) =>
    fetch(typeof input === 'string' ? input.replace(/^https:\/\/discord\.com\/api(?=\/)/, api) : input, options);
  if (globalThis.fetch) globalThis.fetch = redirect(globalThis.fetch);
  const patched = new WeakSet();

  // CommonJS: discord.js itself loads @discordjs/rest this way, also in ES module bots.
  const load = Module._load;
  Module._load = function (request, ...args) {
    const loaded = load.call(this, request, ...args);
    if (request === '@discordjs/rest') patch(loaded);
    if (request === 'undici' && !patched.has(loaded)) {
      patched.add(loaded);
      loaded.fetch = redirect(loaded.fetch);
    }
    return loaded;
  };

  // ES module copy, for scripts with `import { REST } from '@discordjs/rest'`.
  try {
    const entry = Module.createRequire(path.join(process.cwd(), 'x.js')).resolve('@discordjs/rest');
    const esm = entry.replace(/\.js$/, '.mjs');
    if (fs.existsSync(esm)) import(pathToFileURL(esm)).then(patch, () => {});
  } catch {
    // not installed as a direct dependency
  }

  const real = /(^|\.)(discord\.(com|gg|media)|discordapp\.(com|net))\.?$/i;
  const lookup = dns.lookup;
  dns.lookup = function (host, ...args) {
    if (!real.test(host)) return lookup.call(this, host, ...args);
    const error = Object.assign(new Error(`fake Discord: blocked a connection to the real ${host}`), { code: 'EFAKEDISCORD' });
    process.nextTick(args[args.length - 1], error);
  };
}
