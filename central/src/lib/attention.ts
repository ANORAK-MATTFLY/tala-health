/** What the team should look at: hospitals that went silent, failed backups, licences about to end, old versions. */
import { hospitals, installations, licences, releases, type Hospital } from "./db.ts";
import { today } from "./licence.ts";

const SILENT_DAYS = 7;
const SOON_DAYS = 30;

export interface Concern { hospital: Hospital; text: string; serious: boolean }

export async function concerns(): Promise<Concern[]> {
  const [all, connected, issued, release] = await Promise.all([
    (await hospitals()).find().sort({ name: 1 }).toArray(),
    (await installations()).find({ revoked: false }).toArray(),
    (await licences()).find().sort({ createdAt: 1 }).toArray(),
    (await releases()).findOne({}, { sort: { createdAt: -1 } }),
  ]);
  const licence = new Map(issued.map((l) => [l.hospitalId, l])); // the last one made wins
  const soon = new Date(Date.now() + SOON_DAYS * 86_400_000).toISOString().slice(0, 10);
  const found: Concern[] = [];
  for (const hospital of all) {
    const say = (text: string, serious = false) => found.push({ hospital, text, serious });
    const its = connected.filter((i) => i.hospitalId === hospital._id);
    const { expires } = licence.get(hospital._id) ?? {};
    if (!its.length) say("Aucune installation connectée");
    if (!expires) say("Pas de licence");
    else if (expires < today()) say("Licence expirée", true);
    else if (expires <= soon) say("La licence expire bientôt");
    for (const i of its) {
      if (Date.now() - i.lastSeenAt.getTime() > SILENT_DAYS * 86_400_000) say(`Plus de nouvelles depuis ${SILENT_DAYS} jours ou plus`, true);
      if (i.status.backup_problem) say("La dernière sauvegarde a échoué", true);
      if (release && i.version !== release._id) say(`Version ${i.version} au lieu de ${release._id}`);
    }
  }
  return found.sort((a, b) => Number(b.serious) - Number(a.serious));
}
