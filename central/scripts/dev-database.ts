/** A MongoDB for development, downloaded the first time. Its data stays in .database/. Stop it with Ctrl+C. */
import { mkdirSync } from "node:fs";
import { MongoMemoryServer } from "mongodb-memory-server";

mkdirSync(".database", { recursive: true });
const server = await MongoMemoryServer.create({ instance: { port: 27018, dbPath: ".database", storageEngine: "wiredTiger" } });
console.log(`MongoDB on ${server.getUri("tala-central")}`);
process.on("SIGINT", async () => {
  await server.stop({ doCleanup: false });
  process.exit();
});
