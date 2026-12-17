import { record, Refused, releases } from "./db.ts";
import { checkRelease, readManifest, releaseId } from "./downloads.ts";

export async function announceRelease(version: string, notes: string, manifest: string, by: string) {
  const [number, signed] = [version.trim(), manifest.trim()];
  if (!/^\d+\.\d+\.\d+$/.test(number)) throw new Refused("Une version s'écrit 1.2.3.");
  if (signed.length > 100_000) throw new Refused("Ce fichier est trop grand pour un fichier .talaupdate.");
  const read = signed ? readManifest(signed) : null;
  if (signed) {
    if (read?.version !== number) throw new Refused(`Ce fichier n'est pas la mise à jour signée de la version ${number}.`);
    await checkRelease(read);
  }
  await (await releases()).updateOne({ _id: read ? releaseId(read) : number },
    { $set: { ...(read?.kind === "model" && { kind: "model" as const }), notes: notes.trim().slice(0, 1000), manifest: signed, createdAt: new Date() } }, { upsert: true });
  await record(by, read?.kind === "model" ? "Modèle annoncé" : "Version annoncée", `${number}${signed ? ", avec ses fichiers" : ""}`);
}
