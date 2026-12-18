/**
 * Studies (#36): every exam of a hospital over a period, and what each breast turned out to be, given by its doctors. Unlike
 * the opinions, which doctors give when they choose, a study counts every exam: its figures can be published.
 *
 * The model and the threshold are those of its first exam; an exam made with others is kept apart. Nothing names a patient:
 * doctors find an exam by the reference kept at the hospital.
 */
import { randomUUID } from "node:crypto";
import { exams, hospitals, record, Refused, studies, type BreastOutcome, type Exam, type Operator, type Study } from "./db.ts";

export const OUTCOMES: Record<BreastOutcome, string> = {
  cancer: "Cancer, confirmé par biopsie",
  benign: "Pas de cancer, confirmé par biopsie",
  no_cancer_followup: "Pas de cancer au suivi",
};

export interface StudyFields { name: string; start: string; end: string; protocol: string; target: number; followUpMonths: number }

export async function openStudy(hospitalId: string, fields: StudyFields, by: Operator): Promise<string> {
  const { name, start, end, protocol, target, followUpMonths } = fields;
  if (!name.trim()) throw new Refused("Donnez un nom à l'étude.");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(start) || !/^\d{4}-\d{2}-\d{2}$/.test(end) || end < start) {
    throw new Refused("Indiquez une date de début, et une date de fin qui vient après.");
  }
  if (!protocol.trim()) throw new Refused("Décrivez le protocole : ce qui compte comme résultat confirmé, et qui l'a écrit.");
  if (!(target > 0) || !(followUpMonths > 0)) throw new Refused("Indiquez le nombre d'examens visé et la durée du suivi.");
  const hospital = await (await hospitals()).findOne({ _id: hospitalId });
  if (!hospital) throw new Refused("Cet hôpital n'existe pas.");
  if (await (await studies()).findOne({ hospitalId, closedAt: null })) {
    throw new Refused("Une étude est déjà en cours dans cet hôpital : clôturez-la d'abord.");
  }
  const _id = randomUUID();
  await (await studies()).insertOne({
    _id, hospitalId, name: name.trim().slice(0, 200), start, end, protocol: protocol.trim().slice(0, 5000),
    target: Math.round(target), followUpMonths: Math.round(followUpMonths), createdBy: by.name, createdAt: new Date(), closedAt: null,
  });
  await record(by.name, "Étude ouverte", `${name.trim()}, ${hospital.name}`);
  return _id;
}

export async function closeStudy(id: string, by: Operator) {
  const study = await (await studies()).findOneAndUpdate({ _id: id, closedAt: null }, { $set: { closedAt: new Date() } });
  if (!study) throw new Refused("Cette étude est déjà close.");
  await record(by.name, "Étude close", study.name);
}

/** For the hospital, at each sync: exams of these dates enter it, and its doctors give outcomes until it is closed. */
export async function openFor(hospitalId: string) {
  const study = await (await studies()).findOne({ hospitalId, closedAt: null });
  return study && { id: study._id, name: study.name, start: study.start, end: study.end, follow_up_months: study.followUpMonths };
}

/** A share with its 95 % margin (Wilson's interval), or null when nothing to count. */
export interface Share { part: number; whole: number; low: number; high: number }

export function share(part: number, whole: number): Share | null {
  if (!whole) return null;
  const z = 1.96, p = part / whole, n = whole;
  const centre = (p + (z * z) / (2 * n)) / (1 + (z * z) / n);
  const half = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / (1 + (z * z) / n);
  return { part, whole, low: Math.max(0, centre - half), high: Math.min(1, centre + half) };
}

export interface Results {
  exams: number; // of its dates, with the study's model and threshold
  apart: number; // made with another model or threshold: not counted
  missing: number; // without an outcome yet
  excluded: { reason: string; count: number }[];
  sensitivity: Share | null; // cancers the model flagged
  falseAlarms: Share | null; // breasts without cancer that it flagged
  lock: { model: string; threshold: number } | null;
}

function inStudy(study: Study) {
  return { hospitalId: study.hospitalId, day: { $gte: new Date(study.start), $lte: new Date(`${study.end}T23:59:59.999Z`) } };
}

export async function results(study: Study): Promise<Results> {
  const all = await (await exams()).find(inStudy(study)).sort({ day: 1, _id: 1 }).toArray();
  const first = all.find((e) => e.model !== undefined);
  const lock = first ? { model: first.model!, threshold: first.threshold! } : null;
  const counted = all.filter((e) => lock && e.model === lock.model && e.threshold === lock.threshold);
  const reasons = new Map<string, number>();
  let [cancers, caught, healthy, flaggedHealthy, missing] = [0, 0, 0, 0, 0];
  for (const exam of counted) {
    const outcome = exam.outcome?.study === study._id ? exam.outcome : undefined;
    if (!outcome) {
      missing++;
    } else if (outcome.excluded) {
      reasons.set(outcome.excluded, (reasons.get(outcome.excluded) ?? 0) + 1);
    } else {
      for (const [side, result] of Object.entries(outcome.breasts ?? {})) {
        const flagged = exam.breasts?.find((b) => b.side === side)?.flagged;
        if (flagged === undefined) continue;
        if (result === "cancer") [cancers, caught] = [cancers + 1, caught + Number(flagged)];
        else [healthy, flaggedHealthy] = [healthy + 1, flaggedHealthy + Number(flagged)];
      }
    }
  }
  return {
    exams: counted.length, apart: all.length - counted.length, missing,
    excluded: [...reasons].map(([reason, count]) => ({ reason, count })).sort((a, b) => b.count - a.count),
    sensitivity: share(caught, cancers), falseAlarms: share(flaggedHealthy, healthy), lock,
  };
}

/** One line per breast of each exam counted, for an article or an authority. No patient. */
export async function exportCsv(study: Study): Promise<string> {
  const { lock } = await results(study);
  const lines = ["exam,day,side,score,flagged,outcome,excluded,model,threshold"];
  const quote = (value: unknown) => `"${String(value ?? "").replaceAll('"', '""')}"`;
  for (const exam of await (await exams()).find(inStudy(study)).sort({ day: 1, _id: 1 }).toArray() as Exam[]) {
    if (!lock || exam.model !== lock.model || exam.threshold !== lock.threshold) continue;
    const outcome = exam.outcome?.study === study._id ? exam.outcome : undefined;
    for (const breast of exam.breasts ?? []) {
      lines.push([exam._id.split(":")[1]!.slice(0, 8).toUpperCase(), exam.day?.toISOString().slice(0, 10), breast.side, breast.score,
        breast.flagged, outcome?.breasts?.[breast.side as "L" | "R"] ?? "", outcome?.excluded ?? "", exam.model, exam.threshold]
        .map(quote).join(","));
    }
  }
  return `${lines.join("\n")}\n`;
}
