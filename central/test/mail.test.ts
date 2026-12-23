import assert from "node:assert/strict";
import { after, beforeEach, test } from "node:test";
import type { AddressInfo } from "node:net";
import { SMTPServer } from "smtp-server";
import { stop } from "./setup.ts";

const db = await import("../src/lib/db.ts");
const mail = await import("../src/lib/mail.ts");
const { checkAlerts } = await import("../src/lib/alerts.ts");
const operators = await import("../src/lib/operators.ts");
const hospitals = await import("../src/lib/hospitals.ts");
const { issueLicence, today } = await import("../src/lib/licence.ts");
const help = await import("../src/lib/help.ts");

let received: { to: string; content: string }[] = [];
let broken = false;
const server = new SMTPServer({
  authOptional: true,
  disabledCommands: ["STARTTLS"],
  onData(stream, session, done) {
    const parts: Buffer[] = [];
    stream.on("data", (part: Buffer) => parts.push(part));
    stream.on("end", () => {
      if (broken) return done(new Error("Boîte pleine"));
      received.push({ to: session.envelope.rcptTo[0]!.address, content: Buffer.concat(parts).toString() });
      done();
    });
  },
});
await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
const smtp = `smtp://127.0.0.1:${(server.server.address() as AddressInfo).port}`;

after(async () => {
  await new Promise<void>((resolve) => server.close(resolve));
  await stop();
});

beforeEach(async () => {
  for (const { name } of await (await db.database()).listCollections({ type: "collection" }).toArray()) {
    await (await db.database()).collection(name).deleteMany({});
  }
  delete process.env.SMTP_URL;
  await operators.createOperator("chef@tala.cd", "Chef", "admin", "test");
  await operators.createOperator("lecteur@tala.cd", "Léa", "viewer", "test");
  Object.assign(process.env, { SMTP_URL: smtp, MAIL_FROM: "TALA Central <central@tala.cd>", PUBLIC_URL: "https://central.tala.cd/" });
  [received, broken] = [[], false];
});

/** Once nothing waits any more: pages do not wait for the mail server, but the tests must. */
async function settled(count: number) {
  for (let i = 0; i < 100 && received.length < count; i++) await new Promise((r) => setTimeout(r, 30));
  await new Promise((r) => setTimeout(r, 60));
  return received.toSorted((a, b) => a.to.localeCompare(b.to));
}

const chef = async () => (await (await db.operators()).findOne({ email: "chef@tala.cd" }))!;

/** The text of the e-mail, whatever its encoding. */
function text({ content }: { content: string }) {
  const [head, ...body] = content.split("\r\n\r\n");
  const raw = body.join("\r\n\r\n");
  return /base64/i.test(head!) ? Buffer.from(raw, "base64").toString()
    : Buffer.from(raw.replace(/=\r\n/g, "").replace(/=([0-9A-F]{2})/g, (_, h) => String.fromCharCode(parseInt(h, 16))), "latin1").toString();
}

test("nothing is sent or kept when e-mails are not set up", async () => {
  delete process.env.SMTP_URL;
  await mail.writeToAdmins("essai", "Bonjour");
  assert.equal(await (await db.mails()).countDocuments(), 0);
  assert.equal((await mail.mailState()).configured, false);
});

test("a new account is told to the administrators and to the person, without the password", async () => {
  const password = await operators.createOperator("ana@tala.cd", "Ana", "reviewer", "Chef");
  const [toAna, toChef, ...others] = await settled(2);
  assert.deepEqual([toAna!.to, toChef!.to, others.length], ["ana@tala.cd", "chef@tala.cd", 0]); // not Léa
  assert.match(text(toChef!), /Chef a créé un compte pour Ana/);
  assert.match(text(toChef!), /https:\/\/central\.tala\.cd\/team/);
  assert.ok(!text(toAna!).includes(password) && !text(toChef!).includes(password));
});

test("a locked account is told to the administrators", async () => {
  for (let i = 0; i < 5; i++) await assert.rejects(operators.signIn("lecteur@tala.cd", "faux"));
  const [only, ...others] = await settled(1);
  assert.equal(others.length, 0);
  assert.match(text(only!), /Trop d'essais de connexion au compte de Léa/);
});

test("something serious at a hospital is told once, and again when it comes back", async () => {
  const by = await chef();
  const id = await hospitals.createHospital("HGR Goma", "", "", by);
  await checkAlerts();
  assert.equal((await settled(0)).length, 0); // a new hospital has no licence yet: not worth an e-mail
  await issueLicence(id, "Standard", today(), "Chef");
  await Promise.all([checkAlerts(), checkAlerts()]);
  await checkAlerts();
  assert.equal((await settled(1)).length, 1);
  assert.match(text(received[0]!), /HGR Goma : La licence expire bientôt/);
  assert.ok(text(received[0]!).includes(`https://central.tala.cd/hospitals/${id}`));
  await issueLicence(id, "Standard", "2099-12-31", "Chef");
  await checkAlerts();
  await issueLicence(id, "Standard", today(), "Chef");
  await checkAlerts();
  assert.equal((await settled(2)).length, 2);
});

test("a mail server that fails loses nothing, and the page says why", async () => {
  broken = true;
  await mail.writeToAdmins("essai", "Bonjour");
  for (let i = 0; i < 100 && !(await mail.mailState()).problem; i++) await new Promise((r) => setTimeout(r, 30));
  const state = await mail.mailState();
  assert.equal(state.waiting, 1);
  assert.match(state.problem, /Boîte pleine|450|550|Message/);
  broken = false;
  assert.equal(await mail.sendWaiting(), 0); // not at once
  assert.equal(await mail.sendWaiting(new Date(Date.now() + 11 * 60_000)), 1);
  assert.equal((await mail.mailState()).problem, "");
  assert.equal(await mail.sendWaiting(new Date(Date.now() + 60 * 60_000)), 0); // once
});

test("a name cannot add a recipient or a line to the e-mail", async () => {
  await mail.writeTo(["chef@tala.cd"], "compte\r\nBcc: autre@tala.cd", "Bonjour");
  const [only, ...others] = await settled(1);
  assert.equal(others.length, 0);
  assert.ok(!/^Bcc:/m.test(only!.content));
});

test("a request for help is told to the administrators once, without its message", async () => {
  const hospitalId = await hospitals.createHospital("HGR Goma", "Goma", "", await chef());
  const hospital = (await (await db.hospitals()).findOne({ _id: hospitalId }))!;
  const item = { request: "a".repeat(32), author: "Dr Kabila", message: "Mme Mbuyi : l'analyse ne finit pas", logs: "" };
  await help.receiveHelp(hospital, item);
  await help.receiveHelp(hospital, item); // sent again after a cut connection
  const [toChef, ...others] = await settled(1);
  assert.equal(others.length, 0); // not the viewer, and once
  assert.match(text(toChef!), /HGR Goma demande de l'aide/);
  assert.match(text(toChef!), /https:\/\/central\.tala\.cd\/help/);
  assert.ok(!text(toChef!).includes("Mbuyi"));
});
