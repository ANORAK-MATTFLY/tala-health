/** Writes .env with new secrets. Never replaces one: the images and the licences would be lost with it. */
import { generateKeyPairSync, randomBytes } from "node:crypto";
import { writeFileSync } from "node:fs";

const { privateKey } = generateKeyPairSync("ed25519");
const content = `MONGODB_URL=${process.env.MONGODB_URL ?? "mongodb://127.0.0.1:27018/tala-central"}
SECRET_KEY=${randomBytes(32).toString("base64")}
LICENCE_PRIVATE_KEY=${privateKey.export({ format: "der", type: "pkcs8" }).toString("base64")}
`;
try {
  writeFileSync(".env", content, { flag: "wx", mode: 0o600 });
  console.log("Wrote .env. Keep a copy of it in a safe place, away from the server.");
} catch {
  console.error(".env already exists: nothing changed.");
  process.exitCode = 1;
}
