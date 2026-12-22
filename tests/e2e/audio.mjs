// Reads sound files through the /play command of the voice skill and counts the Opus packets. No Discord involved.
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [, , command, folder] = process.argv;
const { makeResource } = await import(pathToFileURL(command));
for (const name of ['tone.mp3', 'tone.ogg']) {
  const resource = makeResource(join(folder, name));
  let packets = 0;
  for await (const packet of resource.playStream) packets += packet.length > 0;
  // 2 seconds are 100 packets of 20 ms, encoders add a few
  console.log(`${name}: ${packets} Opus packets`);
  if (packets < 95 || packets > 110) process.exit(1);
}
