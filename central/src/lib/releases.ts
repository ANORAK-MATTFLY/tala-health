import { record, Refused, releases } from "./db.ts";

/** The version a signed file is for. The signature is checked by the hospitals, which do not trust this server. */
function versionOf(manifest: string): string | null {
  const [prefix, content, signature, ...more] = manifest.split(".");
  if (prefix !== "TALAU1" || !content || !signature || more.length) return null;
  try {
    const { version } = JSON.parse(Buffer.from(content, "base64url").toString("utf8"));
    return typeof version === "string" ? version : null;
  } catch {
    return null;
  }
}

export async function announceRelease(version: string, notes: string, manifest: string, by: string) {
  const [number, signed] = [version.trim(), manifest.trim()];
  if (!/^\d+\.\d+\.\d+$/.test(number)) throw new Refused("Une version s'écrit 1.2.3.");
  if (signed.length > 100_000) throw new Refused("Ce fichier est trop grand pour un fichier .talaupdate.");
  if (signed && versionOf(signed) !== number) throw new Refused(`Ce fichier n'est pas la mise à jour signée de la version ${number}.`);
  await (await releases()).updateOne({ _id: number },
    { $set: { notes: notes.trim().slice(0, 1000), manifest: signed, createdAt: new Date() } }, { upsert: true });
  await record(by, "Version annoncée", `${number}${signed ? ", avec ses fichiers" : ""}`);
}
