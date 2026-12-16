/**
 * Licences: a signed text that a hospital checks without internet. "TALA1.<content>.<signature>", both in base64url.
 * Read by backend/src/tala/central/licence.py. An expired one only shows a warning there: it never stops an analysis.
 */
import { createPrivateKey, createPublicKey, randomUUID, sign } from "node:crypto";
import { licencePrivateKey } from "./config.ts";
import { hospitals, licences, record, Refused, type Licence } from "./db.ts";

export const PLANS = ["Évaluation", "Standard"];

const privateKey = () => createPrivateKey({ key: licencePrivateKey(), format: "der", type: "pkcs8" });

/** 32 bytes in base64: what the hospitals need to check licences. */
export const licencePublicKey = () =>
  Buffer.from(createPublicKey(privateKey()).export({ format: "jwk" }).x!, "base64url").toString("base64");

export async function issueLicence(hospitalId: string, plan: string, expires: string, by: string): Promise<Licence> {
  const hospital = await (await hospitals()).findOne({ _id: hospitalId });
  if (!hospital) throw new Refused("Cet hôpital n'existe pas.");
  if (!PLANS.includes(plan)) throw new Refused("Cette formule n'existe pas.");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(expires) || Number.isNaN(Date.parse(expires))) throw new Refused("Cette date n'est pas valide.");
  if (expires < today()) throw new Refused("La date de fin est déjà passée.");
  const _id = randomUUID();
  const content = { id: _id, hospital_id: hospitalId, hospital: hospital.name, plan, issued: today(), expires };
  const signed = `TALA1.${Buffer.from(JSON.stringify(content)).toString("base64url")}`;
  const licence: Licence = {
    _id, hospitalId, plan, expires, file: `${signed}.${sign(null, Buffer.from(signed), privateKey()).toString("base64url")}`,
    createdAt: new Date(), createdBy: by,
  };
  await (await licences()).insertOne(licence);
  await record(by, "Licence créée", `${hospital.name} : ${plan}, jusqu'au ${expires}`);
  return licence;
}

/** The last one made counts, even if an older one ends later. */
export const currentLicence = async (hospitalId: string) =>
  (await licences()).findOne({ hospitalId }, { sort: { createdAt: -1 } });

export const today = () => new Date().toISOString().slice(0, 10);
