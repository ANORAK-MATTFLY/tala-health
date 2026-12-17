import assert from "node:assert/strict";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { after, beforeEach, test } from "node:test";
import { stop } from "./setup.ts";

const db = await import("../src/lib/db.ts");
const { Unacceptable } = await import("../src/lib/intake.ts");
const { downloadLink } = await import("../src/lib/downloads.ts");
const { announceRelease } = await import("../src/lib/releases.ts");

/** Plays GitHub, with one private release. */
const asset = { id: 7, name: "Setup.exe", size: 466, digest: `sha256:${"a".repeat(64)}` };
let published = [asset];
const server = createServer((request, response) => {
  if (request.headers.authorization !== "Bearer jeton") return response.writeHead(401).end("{}");
  if (request.url === "/repos/ANORAK-MATTFLY/tala-health/releases/tags/v1.2.0") return response.end(JSON.stringify({ assets: published }));
  if (request.url === "/repos/ANORAK-MATTFLY/tala-health/releases/tags/model-v1.2.0") return response.end(JSON.stringify({ assets: [{ ...asset, name: "tala-model-1.2.0.zip" }] }));
  if (request.url === "/repos/ANORAK-MATTFLY/tala-health/releases/assets/7" && request.headers.accept === "application/octet-stream") {
    return response.writeHead(302, { Location: "https://files.github/Setup.exe?temporary" }).end();
  }
  response.writeHead(404).end("{}");
});
await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
process.env.GITHUB_API = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;

after(async () => {
  server.close();
  await stop();
});
beforeEach(async () => {
  await (await db.releases()).deleteMany({});
  process.env.GITHUB_TOKEN = "jeton";
  published = [asset];
});

const hospital = { _id: "h", name: "HGR Goma" } as Parameters<typeof downloadLink>[0];
const signed = (version = "1.2.0", file: object = {}) => `TALAU1.${Buffer.from(JSON.stringify({
  version, notes: "", files: { windows: { name: "Setup.exe", size: 466, sha256: "a".repeat(64), url: "", ...file } },
})).toString("base64url")}.c2lnbg`;
const status = (code: number) => (error: unknown) => error instanceof Unacceptable && error.status === code;
const refused = (message: RegExp) => ({ message });

test("a hospital gets a private link to an announced version, and to nothing else", async () => {
  await assert.rejects(downloadLink(hospital, { version: "1.2.0", system: "windows" }), status(404)); // not announced
  await announceRelease("1.2.0", "", signed(), "Chef");
  assert.deepEqual(await downloadLink(hospital, { version: "1.2.0", system: "windows" }), { url: "https://files.github/Setup.exe?temporary" });
  await assert.rejects(downloadLink(hospital, { version: "1.2.0", system: "macos" }), status(404)); // not in this version
  for (const query of [{ version: "../../x", system: "windows" }, { version: "1.2.0", system: "linux" }, {}]) {
    await assert.rejects(downloadLink(hospital, query), status(400));
  }
});

test("a version is announced only if GitHub has the files that were signed", async () => {
  await assert.rejects(announceRelease("1.3.0", "", signed("1.3.0"), "Chef"), refused(/n'est pas publiée/));
  await assert.rejects(announceRelease("1.2.0", "", signed("1.2.0", { sha256: "b".repeat(64) }), "Chef"), refused(/a changé/));
  await assert.rejects(announceRelease("1.2.0", "", signed("1.2.0", { name: "Autre.exe" }), "Chef"), refused(/n'a pas Autre.exe/));
  process.env.GITHUB_TOKEN = "perime";
  await assert.rejects(announceRelease("1.2.0", "", signed(), "Chef"), refused(/GITHUB_TOKEN/));
  assert.equal(await (await db.releases()).countDocuments(), 0);
});

test("the app and the model may have the same number, and are not mixed up", async () => {
  const model = `TALAM1.${Buffer.from(JSON.stringify({
    version: "1.2.0", notes: "", files: { model: { name: "tala-model-1.2.0.zip", size: 466, sha256: "a".repeat(64), url: "" } },
  })).toString("base64url")}.c2lnbg`;
  await announceRelease("1.2.0", "", model, "Chef");
  await assert.rejects(downloadLink(hospital, { version: "1.2.0", system: "windows" }), status(404));
  assert.ok((await downloadLink(hospital, { version: "1.2.0", system: "model" })).url);
  await announceRelease("1.2.0", "", signed(), "Chef");
  assert.ok((await downloadLink(hospital, { version: "1.2.0", system: "windows" })).url);
  assert.ok((await downloadLink(hospital, { version: "1.2.0", system: "model" })).url);
  assert.deepEqual((await (await db.releases()).find().toArray()).map((r) => r._id).sort(), ["1.2.0", "model-1.2.0"]);
});

test("without the token, a version can still be announced for USB sticks", async () => {
  delete process.env.GITHUB_TOKEN;
  await announceRelease("1.2.0", "", signed(), "Chef");
  await assert.rejects(downloadLink(hospital, { version: "1.2.0", system: "windows" }), refused(/clé USB/));
});
