/** Hospitals asking the team for help, and the team's answers (#39). */
import { helpRequests, hospitals, record, Refused, type Hospital } from "./db.ts";
import { writeToAdmins } from "./mail.ts";

export const MAX_MESSAGE = 4000;
export const MAX_LOGS = 60_000;
export const MAX_ANSWER = 4000;
/** How long an answer is given again to the hospital: a sync whose answer was lost must not lose it. */
const ANSWERS_DAYS = 90;

export interface HelpItem { request: string; author: string; message: string; logs: string }

/** Once per request, also when it comes twice. The e-mail names the hospital only: the message may name a patient. */
export async function receiveHelp(hospital: Hospital, item: HelpItem) {
  const result = await (await helpRequests()).updateOne({ _id: `${hospital._id}:${item.request}` }, {
    $setOnInsert: {
      hospitalId: hospital._id, request: item.request, author: item.author, message: item.message, logs: item.logs,
      receivedAt: new Date(), answer: "", answeredAt: null, answeredBy: "",
    },
  }, { upsert: true });
  if (!result.upsertedCount) return;
  await record(hospital.name, "Demande d'aide reçue", item.author);
  await writeToAdmins(`demande d'aide de ${hospital.name}`,
    `${hospital.name} demande de l'aide. Lisez sa demande et répondez-y dans TALA Central : la réponse s'affichera dans son application.`,
    "/help");
}

/** Sent again, changed, until the hospital has it: an answer replaces the previous one. */
export async function answerHelp(id: string, answer: string, by: string) {
  const text = answer.trim();
  if (!text) throw new Refused("Écrivez la réponse.");
  if (text.length > MAX_ANSWER) throw new Refused(`La réponse dépasse ${MAX_ANSWER} caractères.`);
  const request = await (await helpRequests()).findOneAndUpdate({ _id: id },
    { $set: { answer: text, answeredAt: new Date(), answeredBy: by } });
  if (!request) throw new Refused("Cette demande n'existe plus.");
  const hospital = await (await hospitals()).findOne({ _id: request.hospitalId });
  await record(by, "Demande d'aide répondue", hospital?.name ?? "");
}

/** For a hospital's sync. */
export async function answersFor(hospitalId: string) {
  const since = new Date(Date.now() - ANSWERS_DAYS * 86_400_000);
  const answered = await (await helpRequests()).find({ hospitalId, answeredAt: { $gt: since } }).toArray();
  return answered.map((h) => ({ request: h.request, text: h.answer, at: h.answeredAt!.toISOString() }));
}

export async function waitingHelp() {
  return (await helpRequests()).countDocuments({ answeredAt: null });
}
