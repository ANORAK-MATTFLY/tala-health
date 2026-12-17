/** What hospitals send. Everything may come twice, after a cut connection: the same identifiers then change nothing. */
import { randomUUID } from "node:crypto";
import { finished } from "node:stream/promises";
import * as z from "zod";
import { encrypt, hash, newToken, normalise } from "./crypto.ts";
import {
  deletedExams, enrolments, exams, hospitals, imageFiles, images, installations, record, releases,
  type Exam, type Hospital, type Installation,
} from "./db.ts";
import { currentLicence, licencePublicKey } from "./licence.ts";
import { isPlainPng } from "./png.ts";
import { removeImages } from "./training.ts";

/** The answer is an HTTP error; the message is for the log of the hospital's server, or its administrator. */
export class Unacceptable extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const version = z.string().max(40);
const kind = z.enum(["server", "computer"]);
const Enrol = z.object({ code: z.string().max(100), kind, version });

export async function enrol(body: unknown) {
  const { code, kind, version } = parse(Enrol, body);
  // Deleted in the same step, so it works once.
  const enrolment = await (await enrolments()).findOneAndDelete({ _id: hash(normalise(code)), expiresAt: { $gt: new Date() } });
  const hospital = enrolment && (await (await hospitals()).findOne({ _id: enrolment.hospitalId }));
  if (!hospital) throw new Unacceptable(403, "Ce code est incorrect, a déjà servi ou n'est plus valable.");
  const key = newToken();
  const now = new Date();
  await (await installations()).insertOne({
    _id: randomUUID(), hospitalId: hospital._id, keyHash: hash(key), kind, version, status: {}, createdAt: now,
    lastSeenAt: now, revoked: false,
  });
  await record(hospital.name, "Installation connectée", kind === "server" ? "serveur" : "ordinateur seul");
  return { key, licence_public_key: licencePublicKey(), ...(await stateFor(hospital)) };
}

export async function authenticate(authorization: string | null): Promise<{ installation: Installation; hospital: Hospital }> {
  const key = /^Bearer (\S{20,100})$/.exec(authorization ?? "")?.[1];
  const installation = key && (await (await installations()).findOne({ keyHash: hash(key), revoked: false }));
  const hospital = installation && (await (await hospitals()).findOne({ _id: installation.hospitalId }));
  if (!installation || !hospital) throw new Unacceptable(401, "Cette installation n'est pas ou plus connectée à TALA Central.");
  return { installation, hospital };
}

async function stateFor(hospital: Hospital) {
  const [licence, release, model, deleted] = await Promise.all([
    currentLicence(hospital._id),
    (await releases()).findOne({ kind: { $exists: false } }, { sort: { createdAt: -1 } }),
    (await releases()).findOne({ kind: "model" }, { sort: { createdAt: -1 } }),
    (await deletedExams()).find({ hospitalId: hospital._id }, { sort: { at: -1 }, limit: SHOWN_DELETIONS }).toArray(),
  ]);
  return {
    hospital: hospital.name,
    licence: licence?.file ?? null,
    images_allowed: hospital.imagesAllowed,
    release: release && { version: release._id, notes: release.notes, manifest: release.manifest ?? "" },
    // Versions of the app from before models were separate leave it out.
    // For a hospital server restored from an old backup, which would not know them.
    deleted_exams: deleted.map((d) => d.exam),
    model: model && { version: model._id.replace("model-", ""), notes: model.notes, manifest: model.manifest ?? "" },
  };
}

const id = z.string().regex(/^[0-9a-f]{32}$/);
const side = z.enum(["L", "R"]);
const share = z.number().min(0).max(1);

const ExamItem = z.object({
  kind: z.literal("exam"),
  exam: id,
  day: z.iso.date(),
  model: z.string().max(100),
  threshold: share,
  version,
  seconds: z.number().min(0).max(3600),
  images: z.number().int().min(1).max(20),
  breasts: z.array(z.object({
    side: side.or(z.literal("")), views: z.number().int().min(0).max(20), score: share, flagged: z.boolean(),
    outcome: z.string().max(40),
  })).max(2),
});
const FeedbackItem = z.object({
  kind: z.literal("feedback"), exam: id, side, agrees: z.boolean(),
  conclusion: z.enum(["cancer", "no_cancer", "unknown"]), basis: z.enum(["biopsy", "radiologist", "none"]),
});
/** Deleted for good at the hospital: its figures, the doctors' opinions and its images go too. */
const DeletionItem = z.object({ kind: z.literal("deletion"), exam: id });
const Item = z.discriminatedUnion("kind", [ExamItem, FeedbackItem, DeletionItem]);
const SHOWN_DELETIONS = 5000;

const Sync = z.object({
  version,
  kind,
  status: z.object({
    system: z.string().max(100).optional(), accounts: z.number().int().min(0).optional(),
    pending: z.number().int().min(0).optional(), last_backup: z.string().max(40).nullable().optional(),
    backup_problem: z.string().max(300).optional(),
  }),
  items: z.array(z.unknown()).max(200),
});

export async function sync({ installation, hospital }: Awaited<ReturnType<typeof authenticate>>, body: unknown) {
  const { version, kind, status, items } = parse(Sync, body);
  await (await installations()).updateOne({ _id: installation._id }, { $set: { version, kind, status, lastSeenAt: new Date() } });
  let refused = 0;
  const writes = [];
  const read = items.map((raw) => Item.safeParse(raw));
  refused += read.filter((r) => !r.success).length; // one bad item must not block the others forever
  const valid = read.flatMap((r) => (r.success ? [r.data] : []));
  for (const item of valid) if (item.kind === "deletion") await forget(hospital, item.exam);
  const forgotten = await deletedAmong(hospital, valid.map((i) => i.exam));
  for (const item of valid) {
    if (item.kind === "deletion" || forgotten.has(item.exam)) continue; // what comes after its deletion is not taken
    const filter = { _id: `${hospital._id}:${item.exam}` };
    const owner = { hospitalId: hospital._id };
    let set: Partial<Exam> | Record<string, unknown>;
    if (item.kind === "exam") {
      const { kind: _, exam: __, day, ...figures } = item;
      set = { ...figures, day: new Date(day), installationId: installation._id };
    } else {
      const { agrees, conclusion, basis } = item;
      set = { [`feedback.${item.side}`]: { agrees, conclusion, basis } };
    }
    writes.push({ updateOne: { filter, update: { $set: set, $setOnInsert: owner }, upsert: true } });
  }
  if (writes.length) await (await exams()).bulkWrite(writes);
  return { refused, ...(await stateFor(hospital)) };
}

async function forget(hospital: Hospital, exam: string) {
  const _id = `${hospital._id}:${exam}`;
  const known = await (await deletedExams()).findOne({ _id });
  if (known) return;
  await (await deletedExams()).insertOne({ _id, hospitalId: hospital._id, exam, at: new Date() });
  await (await exams()).deleteOne({ _id });
  const removed = await removeImages({ examId: _id });
  await record(hospital.name, "Examen supprimé par l'hôpital", `${exam.slice(0, 8).toUpperCase()}${removed ? `, ${removed} images` : ""}`);
}

async function deletedAmong(hospital: Hospital, exams: string[]): Promise<Set<string>> {
  const found = await (await deletedExams()).find({ _id: { $in: exams.map((e) => `${hospital._id}:${e}`) } }).toArray();
  return new Set(found.map((d) => d.exam));
}

const ImageQuery = z.object({ exam: id, side, view: z.enum(["CC", "MLO"]) });
export const MAX_IMAGE_BYTES = 10 * 1024 * 1024;

export async function receiveImage(hospital: Hospital, imageId: string, query: unknown, content: Buffer) {
  if (!hospital.imagesAllowed) throw new Unacceptable(403, "Cet hôpital n'envoie pas d'images.");
  const { exam, side, view } = parse(ImageQuery, query);
  parse(id, imageId);
  if (content.length > MAX_IMAGE_BYTES || !isPlainPng(content)) throw new Unacceptable(422, "Ce n'est pas une image préparée par TALA Health.");
  const _id = `${hospital._id}:${imageId}`;
  if (await (await images()).findOne({ _id })) return;
  if ((await deletedAmong(hospital, [exam])).size) return; // its exam was deleted meanwhile: the hospital drops it
  const file = `${_id}:${randomUUID()}`; // a try that was cut leaves a file that nothing refers to
  const upload = (await imageFiles()).openUploadStream(file);
  upload.end(encrypt(content, "images"));
  await finished(upload);
  await (await images()).updateOne({ _id }, {
    $setOnInsert: {
      hospitalId: hospital._id, examId: `${hospital._id}:${exam}`, side, view, size: content.length, file, state: "pending",
      reviewedBy: null, receivedAt: new Date(),
    },
  }, { upsert: true });
}

function parse<T>(schema: z.ZodType<T>, value: unknown): T {
  const read = schema.safeParse(value);
  if (!read.success) throw new Unacceptable(400, z.prettifyError(read.error));
  return read.data;
}
