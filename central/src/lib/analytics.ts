/** Figures for the dashboard, from the exams' numbers. `days` back from today; every hospital, or one. */
import { exams } from "./db.ts";

export interface Scope { days: number; hospitalId?: string }

const since = (days: number) => new Date(Date.now() - days * 86_400_000);
const match = ({ days, hospitalId }: Scope) => ({ day: { $gte: since(days) }, ...(hospitalId ? { hospitalId } : {}) });

export interface Totals { exams: number; breasts: number; flagged: number; seconds: number | null }

const GROUP = {
  exams: { $sum: 1 },
  breasts: { $sum: { $size: "$breasts" } },
  flagged: { $sum: { $size: { $filter: { input: "$breasts", cond: "$$this.flagged" } } } },
  seconds: { $avg: "$seconds" },
};

export async function totals(scope: Scope): Promise<Totals> {
  const [row] = await (await exams()).aggregate<Totals>([{ $match: match(scope) }, { $group: { _id: null, ...GROUP } }]).toArray();
  return row ?? { exams: 0, breasts: 0, flagged: 0, seconds: null };
}

export type Grouped = Totals & { _id: string };

export const byHospital = async (scope: Scope) =>
  (await exams()).aggregate<Grouped>([{ $match: match(scope) }, { $group: { _id: "$hospitalId", ...GROUP } }, { $sort: { exams: -1 } }]).toArray();

export type ByModel = Totals & { _id: { model: string; threshold: number; hospitalId: string }; unusual: boolean };

/**
 * The same model should flag a similar share of breasts everywhere. `unusual`: further from the other hospitals than chance
 * explains (3 standard errors), with at least 30 breasts on each side. A different public can also explain it.
 */
export async function byModel(scope: Scope): Promise<ByModel[]> {
  const rows = await (await exams()).aggregate<Omit<ByModel, "unusual">>([
    { $match: match({ days: scope.days }) },
    { $group: { _id: { model: "$model", threshold: "$threshold", hospitalId: "$hospitalId" }, ...GROUP } },
    { $sort: { "_id.model": 1, exams: -1 } },
  ]).toArray();
  return rows.map((row) => {
    const others = rows.filter((r) => r !== row && r._id.model === row._id.model && r._id.threshold === row._id.threshold);
    return { ...row, unusual: differs(row, sum(others)) };
  });
}

const sum = (rows: { breasts: number; flagged: number }[]) =>
  rows.reduce((a, r) => ({ breasts: a.breasts + r.breasts, flagged: a.flagged + r.flagged }), { breasts: 0, flagged: 0 });

export function differs(a: { breasts: number; flagged: number }, b: { breasts: number; flagged: number }): boolean {
  if (a.breasts < 30 || b.breasts < 30) return false;
  const all = (a.flagged + b.flagged) / (a.breasts + b.breasts);
  const error = Math.sqrt(all * (1 - all) * (1 / a.breasts + 1 / b.breasts));
  return error > 0 && Math.abs(a.flagged / a.breasts - b.flagged / b.breasts) > 3 * error;
}

export interface Week { start: string; exams: number }

/** Exams per week, weeks without any included, oldest first. Weeks start on Monday. */
export async function weekly(scope: Scope): Promise<Week[]> {
  const rows = await (await exams()).aggregate<{ _id: Date; exams: number }>([
    { $match: match(scope) },
    { $group: { _id: { $dateTrunc: { date: "$day", unit: "week", startOfWeek: "monday" } }, exams: { $sum: 1 } } },
  ]).toArray();
  const counts = new Map(rows.map((r) => [r._id.toISOString().slice(0, 10), r.exams]));
  const start = since(scope.days);
  start.setUTCHours(0, 0, 0, 0);
  start.setUTCDate(start.getUTCDate() - ((start.getUTCDay() + 6) % 7));
  const weeks: Week[] = [];
  for (; start <= new Date(); start.setUTCDate(start.getUTCDate() + 7)) {
    const key = start.toISOString().slice(0, 10);
    weeks.push({ start: key, exams: counts.get(key) ?? 0 });
  }
  return weeks;
}

export interface Opinions {
  given: number; // breasts with the doctor's opinion
  agrees: number;
  cancers: number; // with a conclusion: biopsy or radiologist
  cancersFlagged: number;
  healthy: number;
  healthyFlagged: number;
}

/** What doctors say of the results. They choose which exams to comment on, so this is not a measure of the model. */
export async function opinions(scope: Scope): Promise<Opinions> {
  const count = (condition: object | string) => ({ $sum: { $cond: [condition, 1, 0] } });
  const is = (conclusion: string) => ({ $and: [{ $eq: ["$opinion.v.conclusion", conclusion] }, { $ne: ["$opinion.v.basis", "none"] }] });
  const [row] = await (await exams()).aggregate<Opinions>([
    { $match: { ...match(scope), feedback: { $exists: true } } },
    { $project: { breasts: 1, opinion: { $objectToArray: "$feedback" } } },
    { $unwind: "$opinion" },
    { $set: { breast: { $first: { $filter: { input: "$breasts", cond: { $eq: ["$$this.side", "$opinion.k"] } } } } } },
    { $match: { breast: { $ne: null } } },
    {
      $group: {
        _id: null, given: { $sum: 1 }, agrees: count("$opinion.v.agrees"),
        cancers: count(is("cancer")), cancersFlagged: count({ $and: [is("cancer"), "$breast.flagged"] }),
        healthy: count(is("no_cancer")), healthyFlagged: count({ $and: [is("no_cancer"), "$breast.flagged"] }),
      },
    },
  ]).toArray();
  return row ?? { given: 0, agrees: 0, cancers: 0, cancersFlagged: 0, healthy: 0, healthyFlagged: 0 };
}
