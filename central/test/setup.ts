/** A real MongoDB for the tests, with secrets made for them. */
import { generateKeyPairSync, randomBytes } from "node:crypto";
import { MongoMemoryServer } from "mongodb-memory-server";

const server = await MongoMemoryServer.create();
process.env.MONGODB_URL = server.getUri("test");
delete process.env.SMTP_URL; // a test never writes to anyone
delete process.env.GITHUB_TOKEN;
process.env.SECRET_KEY = randomBytes(32).toString("base64");
process.env.LICENCE_PRIVATE_KEY = generateKeyPairSync("ed25519").privateKey.export({ format: "der", type: "pkcs8" }).toString("base64");

export async function stop() {
  const { disconnect } = await import("../src/lib/db.ts");
  await disconnect();
  await server.stop();
}
