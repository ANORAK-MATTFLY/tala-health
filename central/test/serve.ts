/**
 * A whole TALA Central for the hospital side's test (backend/tests/integration/test_central_server.py): its own database, a
 * hospital, a licence. Needs `pnpm build`. Prints one line of JSON, then runs until it is stopped.
 */
import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { stop } from "./setup.ts";

const port = await new Promise<number>((resolve) => {
  const server = createServer().listen(0, "127.0.0.1", () => {
    const { port } = server.address() as { port: number };
    server.close(() => resolve(port));
  });
});
const url = `http://127.0.0.1:${port}`;
const next = spawn(process.execPath, ["node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1", "-p", String(port)], { stdio: ["ignore", "ignore", "inherit"] });
const end = async () => {
  next.kill();
  await stop();
  process.exit();
};
process.on("SIGTERM", end);
process.on("SIGINT", end);

const db = await import("../src/lib/db.ts");
const { createOperator } = await import("../src/lib/operators.ts");
const hospitals = await import("../src/lib/hospitals.ts");
const { issueLicence } = await import("../src/lib/licence.ts");
await createOperator("chef@tala.cd", "Chef", "admin", "test");
const chef = (await (await db.operators()).findOne({}))!;
const id = await hospitals.createHospital("HGR Goma", "Goma", "", chef);
await issueLicence(id, "Standard", "2099-12-31", "Chef");
await hospitals.setImagesAllowed(id, true, "ACC-TEST", chef);
const { announceRelease } = await import("../src/lib/releases.ts");
await announceRelease("9.9.9", "", `TALAU1.${Buffer.from('{"version":"9.9.9","files":{}}').toString("base64url")}.c2lnbg`, "Chef");
const code = await hospitals.createEnrolmentCode(id, chef);
while (!(await fetch(`${url}/api/health`).then((r) => r.ok, () => false))) await new Promise((r) => setTimeout(r, 200));
console.log(JSON.stringify({ url, code, database: process.env.MONGODB_URL }));

// On each line received: what it holds now. A line {"answer": [id, text]} first answers that request for help, as the team.
const { answerHelp } = await import("../src/lib/help.ts");
process.stdin.on("data", async (line) => {
  const answer = line.toString().trim() ? (JSON.parse(line.toString()) as { answer?: [string, string] }).answer : undefined;
  if (answer) await answerHelp(answer[0], answer[1], "Ana");
  const [exams, images, help] = await Promise.all([(await db.exams()).find().toArray(), (await db.images()).find().toArray(),
    (await db.helpRequests()).find().toArray()]);
  console.log(JSON.stringify({ exams, images, help }));
});
