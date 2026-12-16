import { randomUUID } from "node:crypto";
import { hash, newCode, readable } from "./crypto.ts";
import { enrolments, hospitals, installations, record, Refused, type Operator } from "./db.ts";

export const CODE_DAYS = 7;

export async function createHospital(name: string, city: string, contact: string, by: Operator): Promise<string> {
  if (!name.trim()) throw new Refused("Indiquez le nom de l'hôpital.");
  const _id = randomUUID();
  await (await hospitals()).insertOne({
    _id, name: name.trim().slice(0, 200), city: city.trim().slice(0, 200), contact: contact.trim().slice(0, 500),
    imagesAllowed: false, agreement: "", createdAt: new Date(),
  });
  await record(by.name, "Hôpital créé", name.trim());
  return _id;
}

/** To type in TALA Health, at the hospital. Shown once; only its hash is kept. */
export async function createEnrolmentCode(hospitalId: string, by: Operator): Promise<string> {
  const hospital = await (await hospitals()).findOne({ _id: hospitalId });
  if (!hospital) throw new Refused("Cet hôpital n'existe pas.");
  const code = newCode(16);
  await (await enrolments()).insertOne({ _id: hash(code), hospitalId, expiresAt: new Date(Date.now() + CODE_DAYS * 86_400_000) });
  await record(by.name, "Code de connexion créé", hospital.name);
  return readable(code);
}

/** Images may only come from a hospital that signed an agreement: its reference is kept with the decision. */
export async function setImagesAllowed(hospitalId: string, allowed: boolean, agreement: string, by: Operator) {
  if (allowed && !agreement.trim()) throw new Refused("Indiquez la référence de l'accord signé avec l'hôpital.");
  const hospital = await (await hospitals()).findOneAndUpdate({ _id: hospitalId },
    { $set: { imagesAllowed: allowed, ...(allowed ? { agreement: agreement.trim().slice(0, 300) } : {}) } });
  if (!hospital) throw new Refused("Cet hôpital n'existe pas.");
  await record(by.name, allowed ? "Envoi d'images autorisé" : "Envoi d'images arrêté",
    hospital.name + (allowed ? ` (accord : ${agreement.trim()})` : ""));
}

/** It can no longer send or receive anything. The hospital keeps working. */
export async function revokeInstallation(id: string, by: Operator) {
  const installation = await (await installations()).findOneAndUpdate({ _id: id }, { $set: { revoked: true } });
  if (!installation) throw new Refused("Cette installation n'existe pas.");
  const hospital = await (await hospitals()).findOne({ _id: installation.hospitalId });
  await record(by.name, "Installation déconnectée", hospital?.name);
}
