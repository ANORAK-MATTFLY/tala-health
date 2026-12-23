/** What hospitals send. Everything may come twice, after a cut connection: the same identifiers then change nothing. */
import { randomUUID } from "node:crypto";
import { finished } from "node:stream/promises";
import * as z from "zod";
import { encrypt, hash, newToken, normalise } from "./crypto.ts";
import {
  computers, enrolments, exams, hospitals, imageFiles, images, installations, record, releases,
  type Exam, type Hospital, type Installation,
} from "./db.ts";
import { answersFor, MAX_LOGS, MAX_MESSAGE, receiveHelp } from "./help.ts";
import { currentLicence, licencePublicKey } from "./licence.ts";
import { isPlainPng } from "./png.ts";
import { openFor } from "./studies.ts";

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
  const [licence, release, model, study] = await Promise.all([
    currentLicence(hospital._id),
    (await releases()).findOne({ kind: { $exists: false } }, { sort: { createdAt: -1 } }),
    (await releases()).findOne({ kind: "model" }, { sort: { createdAt: -1 } }),
    openFor(hospital._id),
  ]);
  return {
    hospital: hospital.name,
    licence: licence?.file ?? null,
    images_allowed: hospital.imagesAllowed,
    release: release && { version: release._id, notes: release.notes, manifest: release.manifest ?? "" },
    // Versions of the app from before models were separate leave it out.
    study,
    model: model && { version: model._id.replace("model-", ""), notes: model.notes, manifest: model.manifest ?? "" },
    // The team's answers to its requests for help: older versions of the app leave them out.
    answers: await answersFor(hospital._id),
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
const ComputerFacts = z.object({
  computer: id, version, system: z.string().max(100), memory_gb: z.number().min(0).max(4096).nullable(),
  seconds: z.number().min(0).max(3600).nullable(),
});
/** A computer connected to the hospital server, which passes this on. */
const ComputerItem = ComputerFacts.extend({ kind: z.literal("computer") });
/** What the breasts of an exam of a study turned out to be, or why it is left out (#36). */
const OutcomeItem = z.object({
  kind: z.literal("outcome"), exam: id, study: z.string().max(40),
  breasts: z.record(side, z.enum(["cancer", "benign", "no_cancer_followup"])).optional(),
  excluded: z.string().min(1).max(300).optional(),
}).refine((o) => Boolean(o.breasts) !== Boolean(o.excluded));
/** A request for help, written by an administrator of the hospital (#39). */
const HelpItem = z.object({
  kind: z.literal("help"), request: id, author: z.string().max(200), message: z.string().min(1).max(MAX_MESSAGE),
  logs: z.string().max(MAX_LOGS),
});
const Item = z.union([z.discriminatedUnion("kind", [ExamItem, FeedbackItem, ComputerItem, HelpItem]), OutcomeItem]);

const Sync = z.object({
  version,
  kind,
  status: z.object({
    system: z.string().max(100).optional(), accounts: z.number().int().min(0).optional(),
    pending: z.number().int().min(0).optional(), last_backup: z.string().max(40).nullable().optional(),
    backup_problem: z.string().max(300).optional(),
    // A computer used alone describes itself here.
    ...ComputerFacts.omit({ system: true }).partial().shape,
  }),
  items: z.array(z.unknown()).max(200),
});

export async function sync({ installation, hospital }: Awaited<ReturnType<typeof authenticate>>, body: unknown) {
  const { version, kind, status, items } = parse(Sync, body);
  await (await installations()).updateOne({ _id: installation._id }, { $set: { version, kind, status, lastSeenAt: new Date() } });
  let refused = 0;
  const writes = [];
  for (const raw of items) {
    const read = Item.safeParse(raw);
    if (!read.success) {
      refused++; // one bad item must not block the others forever
      continue;
    }
    const item = read.data;
    if (item.kind === "computer") {
      await seen(hospital, installation, item);
      continue;
    }
    if (item.kind === "help") {
      await receiveHelp(hospital, item);
      continue;
    }
    const filter = { _id: `${hospital._id}:${item.exam}` };
    const owner = { hospitalId: hospital._id };
    let set: Partial<Exam> | Record<string, unknown>;
    if (item.kind === "exam") {
      const { kind: _, exam: __, day, ...figures } = item;
      set = { ...figures, day: new Date(day), installationId: installation._id };
    } else if (item.kind === "outcome") {
      const { study, breasts, excluded } = item;
      set = { outcome: { study, ...(breasts ? { breasts } : { excluded }) } };
    } else {
      const { agrees, conclusion, basis } = item;
      set = { [`feedback.${item.side}`]: { agrees, conclusion, basis } };
    }
    writes.push({ updateOne: { filter, update: { $set: set, $setOnInsert: owner }, upsert: true } });
  }
  if (writes.length) await (await exams()).bulkWrite(writes);
  if (kind === "computer" && status.computer && status.system) {
    await seen(hospital, installation, { computer: status.computer, version, system: status.system,
      memory_gb: status.memory_gb ?? null, seconds: status.seconds ?? null });
  }
  return { refused, ...(await stateFor(hospital)) };
}

async function seen(hospital: Hospital, installation: Installation, facts: z.infer<typeof ComputerFacts>) {
  await (await computers()).updateOne({ _id: `${hospital._id}:${facts.computer}` }, {
    $set: {
      hospitalId: hospital._id, installationId: installation._id, version: facts.version, system: facts.system,
      memoryGb: facts.memory_gb, seconds: facts.seconds, lastSeenAt: new Date(),
    },
  }, { upsert: true });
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
