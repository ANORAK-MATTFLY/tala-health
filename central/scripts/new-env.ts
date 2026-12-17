/** Writes .env with new secrets. Never replaces one: the images and the licences would be lost with it. */
import { generateKeyPairSync, randomBytes } from "node:crypto";
import { writeFileSync } from "node:fs";

const { privateKey } = generateKeyPairSync("ed25519");
const content = `MONGODB_URL=${process.env.MONGODB_URL ?? "mongodb://127.0.0.1:27018/tala-central"}
SECRET_KEY=${randomBytes(32).toString("base64")}
LICENCE_PRIVATE_KEY=${privateKey.export({ format: "der", type: "pkcs8" }).toString("base64")}

# The address of this site, for the links in e-mails
PUBLIC_URL=http://localhost:3000
# E-mails to the administrators: see README.md. Both are needed.
#SMTP_URL=smtps://user:password@mail.example.org:465
#MAIL_FROM=TALA Central <central@example.org>
# Lets hospitals download new versions from the private GitHub releases: see README.md
#GITHUB_TOKEN=github_pat_...
`;
try {
  writeFileSync(".env", content, { flag: "wx", mode: 0o600 });
  console.log("Wrote .env. Keep a copy of it in a safe place, away from the server.");
} catch {
  console.error(".env already exists: nothing changed.");
  process.exitCode = 1;
}
