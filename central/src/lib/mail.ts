/**
 * E-mails to the team. They wait in the database and are tried again for three days, so that a mail server that is down
 * neither loses one nor blocks a page. Hospitals' names only: never anything about an exam, and never a password.
 *
 * Optional: without SMTP_URL, nothing is sent or kept.
 */
import { createTransport } from "nodemailer";
import { mails, operators, type Mail } from "./db.ts";

const TRIES_DAYS = 3;
const RETRY_MINUTES = 10;

export const mailConfigured = () => Boolean(process.env.SMTP_URL && process.env.MAIL_FROM);
const site = () => (process.env.PUBLIC_URL ?? "http://localhost:3000").replace(/\/+$/, "");

/** `path`: the page to open, added at the end. */
export async function writeTo(recipients: string[], subject: string, text: string, path = "/") {
  if (!mailConfigured() || !recipients.length) return;
  const now = new Date();
  const content = `${text}\n\n${site()}${path}\n\nTALA Central`;
  // One each: a wrong address does not stop the others.
  await (await mails()).insertMany(recipients.map((to) => ({
    to, subject: `TALA Central : ${subject}`.replace(/\s+/g, " "), text: content, createdAt: now, nextTry: now, sentAt: null, problem: "",
  })));
  void sendWaiting().catch(console.error); // not awaited: the page does not wait for the mail server
}

export async function writeToAdmins(subject: string, text: string, path?: string) {
  const admins = await (await operators()).find({ role: "admin", active: true }).toArray();
  await writeTo(admins.map((a) => a.email), subject, text, path);
}

/** Sends what is due. Safe to run several times at once: each mail is claimed first. */
export async function sendWaiting(now = new Date()): Promise<number> {
  if (!mailConfigured()) return 0;
  const collection = await mails();
  const transport = createTransport(process.env.SMTP_URL!, {
    from: process.env.MAIL_FROM!, connectionTimeout: 15_000, greetingTimeout: 15_000, socketTimeout: 30_000,
  } as object);
  let sent = 0;
  try {
    for (;;) {
      const mail = await collection.findOneAndUpdate(
        { sentAt: null, nextTry: { $lte: now }, createdAt: { $gt: new Date(now.getTime() - TRIES_DAYS * 86_400_000) } },
        { $set: { nextTry: new Date(now.getTime() + RETRY_MINUTES * 60_000) } }, { sort: { createdAt: 1 } });
      if (!mail) return sent;
      try {
        await transport.sendMail({ from: process.env.MAIL_FROM!, to: mail.to, subject: mail.subject, text: mail.text });
        await collection.updateOne({ _id: mail._id }, { $set: { sentAt: new Date(), problem: "" } });
        sent++;
      } catch (error) {
        console.error("E-mail not sent:", (error as Error).message);
        await collection.updateOne({ _id: mail._id }, { $set: { problem: (error as Error).message.slice(0, 300) } });
      }
    }
  } finally {
    transport.close();
  }
}

export interface MailState { configured: boolean; waiting: number; last: Mail | null; problem: string }

export async function mailState(): Promise<MailState> {
  const collection = await mails();
  const [waiting, last, failed] = await Promise.all([
    collection.countDocuments({ sentAt: null }),
    collection.findOne({ sentAt: { $ne: null } }, { sort: { sentAt: -1 } }),
    collection.findOne({ sentAt: null, problem: { $ne: "" } }, { sort: { createdAt: -1 } }),
  ]);
  return { configured: mailConfigured(), waiting, last, problem: failed?.problem ?? "" };
}
