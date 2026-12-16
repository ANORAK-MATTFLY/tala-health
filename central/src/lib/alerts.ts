/** Tells the administrators by e-mail when something serious appears at a hospital: once, and again if it comes back. */
import { concerns } from "./attention.ts";
import { alerts } from "./db.ts";
import { mailConfigured, sendWaiting, writeToAdmins } from "./mail.ts";

const EVERY_MINUTES = 10;

export async function checkAlerts() {
  if (!mailConfigured()) return; // so that what is wrong now is told once e-mails are set up
  const now = (await concerns()).filter((c) => c.mail);
  const collection = await alerts();
  await collection.deleteMany({ _id: { $nin: now.map((c) => c.key) } });
  const appeared = [];
  for (const concern of now) {
    const { upsertedCount } = await collection.updateOne({ _id: concern.key }, { $setOnInsert: { since: new Date() } }, { upsert: true });
    if (upsertedCount) appeared.push(concern);
  }
  if (!appeared.length) return;
  const one = appeared.length === 1;
  await writeToAdmins(one ? `${appeared[0]!.hospital.name}, ${appeared[0]!.text.toLowerCase()}` : `${appeared.length} points à surveiller`,
    appeared.map((c) => `- ${c.hospital.name} : ${c.text}`).join("\n"), one ? `/hospitals/${appeared[0]!.hospital._id}` : "/");
}

/** For as long as the server runs: see instrumentation.ts. */
export function startAlerts() {
  const run = () => checkAlerts().then(() => sendWaiting()).catch(console.error);
  setInterval(run, EVERY_MINUTES * 60_000).unref();
  void run();
}
