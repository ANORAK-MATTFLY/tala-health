/** Settings, from environment variables. `pnpm new-env` writes a .env with new secrets. */
import { hkdfSync } from "node:crypto";

function required(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is missing: see central/README.md`);
  return value;
}

export const databaseUrl = () => required("MONGODB_URL");

/** A key for one purpose, made from SECRET_KEY. Losing SECRET_KEY loses the images and the second factors. */
export function secretKey(purpose: "second-factor" | "images"): Buffer {
  const secret = Buffer.from(required("SECRET_KEY"), "base64");
  if (secret.length !== 32) throw new Error("SECRET_KEY must be 32 bytes in base64");
  return Buffer.from(hkdfSync("sha256", secret, "", `tala-central/${purpose}`, 32));
}

/** Ed25519, PKCS#8 in base64. Whoever has it can make licences. */
export const licencePrivateKey = () => Buffer.from(required("LICENCE_PRIVATE_KEY"), "base64");
