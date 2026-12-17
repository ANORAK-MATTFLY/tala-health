import assert from "node:assert/strict";
import { createPublicKey, verify } from "node:crypto";
import { after, before, beforeEach, test } from "node:test";
import { deflateSync } from "node:zlib";
import { stop } from "./setup.ts";

const db = await import("../src/lib/db.ts");
const { newCode } = await import("../src/lib/crypto.ts");
const operators = await import("../src/lib/operators.ts");
const hospitals = await import("../src/lib/hospitals.ts");
const licence = await import("../src/lib/licence.ts");
const intake = await import("../src/lib/intake.ts");
const training = await import("../src/lib/training.ts");
const analytics = await import("../src/lib/analytics.ts");
const { announceRelease } = await import("../src/lib/releases.ts");
const { isPlainPng } = await import("../src/lib/png.ts");

before(() => db.database());
after(stop);
beforeEach(async () => {
  for (const { name } of await (await db.database()).listCollections({ type: "collection" }).toArray()) {
    await (await db.database()).collection(name).deleteMany({});
  }
});

const refused = (message: RegExp) => ({ message });
const status = (code: number) => (error: unknown) => error instanceof intake.Unacceptable && error.status === code;

async function admin() {
  await operators.createOperator("Chef@Tala.cd", "Chef", "admin", "test");
  return (await (await db.operators()).findOne({ email: "chef@tala.cd" }))!;
}

async function connected(name = "HGR Goma") {
  const by = await (await db.operators()).findOne({}) ?? await admin();
  const id = await hospitals.createHospital(name, "Goma", "", by);
  const answer = await intake.enrol({ code: await hospitals.createEnrolmentCode(id, by), kind: "server", version: "1.0.0" });
  return { id, by, answer, caller: () => intake.authenticate(`Bearer ${answer.key}`) };
}

const exam = (n: number, more: object = {}) => ({
  kind: "exam", exam: n.toString(16).padStart(32, "0"), day: new Date().toISOString().slice(0, 10), model: "mammo-clip", threshold: 0.42,
  version: "1.0.0", seconds: 12, images: 4,
  breasts: [{ side: "R", views: 2, score: 0.7, flagged: true, outcome: "suspicious" },
    { side: "L", views: 2, score: 0.1, flagged: false, outcome: "no_sign" }], ...more,
});
const sync = (items: unknown[]) => ({ version: "1.0.0", kind: "server", status: { accounts: 3 }, items });

function png(...extra: [string, Buffer][]) {
  const chunk = (type: string, data: Buffer) => {
    const size = Buffer.alloc(4);
    size.writeUInt32BE(data.length);
    return Buffer.concat([size, Buffer.from(type), data, Buffer.alloc(4)]); // the checksum is not ours to check
  };
  const header = Buffer.from([0, 0, 0, 2, 0, 0, 0, 2, 8, 0, 0, 0, 0]);
  return Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), chunk("IHDR", header),
    ...extra.map(([type, data]) => chunk(type, data)), chunk("IDAT", deflateSync(Buffer.alloc(6))), chunk("IEND", Buffer.alloc(0))]);
}

test("a login needs the password, then a new one the first time", async () => {
  const password = await operators.createOperator("a@tala.cd", "Ana", "viewer", "test");
  await assert.rejects(operators.createOperator("A@tala.cd", "Ana", "viewer", "test"), refused(/déjà/));
  await assert.rejects(operators.signIn("a@tala.cd", "faux"), refused(/incorrect/));
  await assert.rejects(operators.signIn("b@tala.cd", "faux"), refused(/incorrect/));
  const token = await operators.signIn(" A@TALA.cd ", password);
  const ana = (await operators.findSession(token))!;
  assert.deepEqual([ana.mustChangePassword, ana.failures], [true, 0]); // the wrong try is forgotten

  // At the first login, the temporary password was just given: it is not asked again.
  await assert.rejects(operators.changePassword(ana, null, "court"), refused(/trop court : 5/));
  await assert.rejects(operators.changePassword(ana, null, password), refused(/déjà/));
  const after = await operators.changePassword(ana, null, "un long mot de passe");
  assert.equal(await operators.findSession(token), null);
  const operator = (await operators.findSession(after))!;
  assert.equal(operator.mustChangePassword, false);
  await assert.rejects(operators.changePassword(operator, null, "un autre mot de passe"), refused(/actuel est incorrect/));
  await operators.changePassword(operator, "un long mot de passe", "un autre mot de passe");
  await assert.rejects(operators.signIn("a@tala.cd", password), refused(/incorrect/));
  assert.ok(await operators.signIn("a@tala.cd", "un autre mot de passe"));
});

test("five wrong tries lock the account", async () => {
  const password = await operators.createOperator("a@tala.cd", "Ana", "viewer", "test");
  for (let i = 0; i < 5; i++) await assert.rejects(operators.signIn("a@tala.cd", "faux"));
  await assert.rejects(operators.signIn("a@tala.cd", password), refused(/bloqué/));
});

test("closing an account or resetting its access ends its sessions", async () => {
  const chef = await admin();
  const password = await operators.createOperator("a@tala.cd", "Ana", "viewer", "test");
  const ana = (await (await db.operators()).findOne({ email: "a@tala.cd" }))!;
  let token = await operators.signIn("a@tala.cd", password);
  await operators.updateOperator(ana._id, { active: false }, chef);
  assert.equal(await operators.findSession(token), null);
  await assert.rejects(operators.signIn("a@tala.cd", password), refused(/incorrect/));
  await operators.updateOperator(ana._id, { active: true }, chef);
  token = await operators.signIn("a@tala.cd", await operators.resetAccess(ana._id, "Chef"));
  assert.ok(await operators.findSession(token));
  await assert.rejects(operators.signIn("a@tala.cd", password));
  await assert.rejects(operators.updateOperator(chef._id, { role: "viewer" }, chef), refused(/votre propre/));
});

test("an enrolment code connects one installation, until it is revoked", async () => {
  const chef = await admin();
  const id = await hospitals.createHospital("HGR Goma", "Goma", "", chef);
  const code = await hospitals.createEnrolmentCode(id, chef);
  const answer = await intake.enrol({ code: code.toLowerCase(), kind: "server", version: "1.0.0" });
  assert.equal(answer.hospital, "HGR Goma");
  await assert.rejects(intake.enrol({ code, kind: "server", version: "1.0.0" }), status(403));
  const { installation } = await intake.authenticate(`Bearer ${answer.key}`);
  assert.ok(!JSON.stringify(installation).includes(answer.key));
  await hospitals.revokeInstallation(installation._id, chef);
  for (const header of [`Bearer ${answer.key}`, "Bearer faux", null]) await assert.rejects(intake.authenticate(header), status(401));

  const late = await hospitals.createEnrolmentCode(id, chef);
  await (await db.enrolments()).updateMany({}, { $set: { expiresAt: new Date(0) } });
  await assert.rejects(intake.enrol({ code: late, kind: "server", version: "1.0.0" }), status(403));
});

test("a licence is signed, and reaches the hospital", async () => {
  const { id, answer, caller } = await connected();
  assert.equal(answer.licence, null);
  await assert.rejects(licence.issueLicence(id, "Standard", "2020-01-01", "Chef"), refused(/passée/));
  await assert.rejects(licence.issueLicence(id, "Gratuit", "2099-12-31", "Chef"), refused(/formule/));
  await licence.issueLicence(id, "Standard", "2099-12-31", "Chef");
  const file = (await intake.sync(await caller(), sync([]))).licence!;
  const [prefix, content, signature] = file.split(".");
  const key = createPublicKey({ format: "jwk", key: { kty: "OKP", crv: "Ed25519", x: Buffer.from(answer.licence_public_key, "base64").toString("base64url") } });
  assert.ok(verify(null, Buffer.from(`${prefix}.${content}`), key, Buffer.from(signature!, "base64url")));
  const read = JSON.parse(Buffer.from(content!, "base64url").toString());
  assert.deepEqual([read.hospital, read.plan, read.expires], ["HGR Goma", "Standard", "2099-12-31"]);
});

test("exams and feedback are counted once, in any order", async () => {
  const { id, caller } = await connected();
  const feedback = { kind: "feedback", exam: exam(1).exam, side: "R", agrees: false, conclusion: "no_cancer", basis: "biopsy" };
  await intake.sync(await caller(), sync([feedback]));
  assert.equal((await analytics.totals({ days: 30 })).exams, 0);
  const answer = await intake.sync(await caller(), sync([exam(1), exam(2), exam(2), { kind: "exam", patient: "Marie" }]));
  assert.equal(answer.refused, 1);
  await intake.sync(await caller(), sync([exam(1), { ...feedback, side: "L", agrees: true, conclusion: "cancer" }]));

  assert.deepEqual(await analytics.totals({ days: 30 }), { _id: null, exams: 2, breasts: 4, flagged: 2, seconds: 12 });
  assert.deepEqual(await analytics.opinions({ days: 30, hospitalId: id }),
    { _id: null, given: 2, agrees: 1, cancers: 1, cancersFlagged: 0, healthy: 1, healthyFlagged: 1 });
  assert.equal((await analytics.totals({ days: 30, hospitalId: "autre" })).exams, 0);
  const weeks = await analytics.weekly({ days: 30 });
  assert.ok(weeks.length >= 5);
  assert.equal(weeks.reduce((n, w) => n + w.exams, 0), 2);
  assert.equal((await (await db.installations()).findOne({}))?.status.accounts, 3);
});

test("a hospital cannot change another's exams, nor send unknown fields", async () => {
  const goma = await connected();
  const uvira = await connected("Uvira");
  await intake.sync(await goma.caller(), sync([exam(1)]));
  await intake.sync(await uvira.caller(), sync([exam(1, { seconds: 999, patient: "Marie" })]));
  assert.equal((await analytics.totals({ days: 30, hospitalId: goma.id })).seconds, 12);
  assert.ok(!JSON.stringify(await (await db.exams()).find().toArray()).includes("Marie"));
  await assert.rejects(intake.sync(await goma.caller(), { items: [] }), status(400));
});

test("a model that flags far more in one hospital is reported", () => {
  assert.equal(analytics.differs({ breasts: 200, flagged: 80 }, { breasts: 800, flagged: 80 }), true);
  assert.equal(analytics.differs({ breasts: 200, flagged: 24 }, { breasts: 800, flagged: 80 }), false);
  assert.equal(analytics.differs({ breasts: 10, flagged: 9 }, { breasts: 800, flagged: 80 }), false);
});

test("only a plain grayscale PNG is accepted", () => {
  assert.equal(isPlainPng(png()), true);
  assert.equal(isPlainPng(png(["tEXt", Buffer.from("Patient\0Marie")])), false);
  assert.equal(isPlainPng(Buffer.concat([png(), Buffer.from("Marie")])), false);
  assert.equal(isPlainPng(Buffer.from("DICM")), false);
  assert.equal(isPlainPng(png().subarray(0, 40)), false);
});

test("images need an agreement, are encrypted, reviewed, and can be withdrawn", async () => {
  const { id, by, caller } = await connected();
  const send = async (n: number) =>
    intake.receiveImage((await caller()).hospital, n.toString(16).padStart(32, "0"), { exam: exam(1).exam, side: "R", view: "CC" }, png());
  await assert.rejects(send(1), status(403));
  await assert.rejects(hospitals.setImagesAllowed(id, true, " ", by), refused(/accord/));
  await hospitals.setImagesAllowed(id, true, "ACC-2026-01", by);
  await send(1);
  await send(1);
  await send(2);
  const images = await db.images();
  assert.equal(await images.countDocuments({ state: "pending" }), 2);
  const [first, second] = await images.find().sort({ _id: 1 }).toArray();
  assert.ok((await training.readImage(first!)).equals(png()));
  const stored = await (await db.database()).collection("imageFiles.chunks").findOne({});
  assert.ok(!Buffer.from(stored!.data.buffer).includes("IHDR"));

  await training.review(first!._id, true, by);
  await assert.rejects(training.review(first!._id, false, by), refused(/déjà/));
  await training.review(second!._id, false, by);
  assert.equal(await (await db.database()).collection("imageFiles.files").countDocuments(), 1);
  await send(2); // a rejected image does not come back
  assert.equal(await images.countDocuments({ state: "pending" }), 0);
  assert.equal(await training.withdraw({ hospitalId: id }, by, "HGR Goma"), 2);
  assert.equal(await (await db.database()).collection("imageFiles.files").countDocuments(), 0);
  await assert.rejects(intake.receiveImage((await caller()).hospital, "../x", { exam: exam(1).exam, side: "R", view: "CC" }, png()), status(400));
  assert.ok((await (await db.audit()).countDocuments()) > 5);
  assert.equal(newCode(16).length, 16);
});

test("an exam deleted at the hospital is deleted here, with its opinions and images, and never comes back", async () => {
  const { id, by, caller } = await connected();
  await hospitals.setImagesAllowed(id, true, "ACC-2026-02", by);
  const [kept, deleted] = [exam(1), exam(2)];
  const image = async (n: number, e: { exam: string }) =>
    intake.receiveImage((await caller()).hospital, n.toString(16).padStart(32, "0"), { exam: e.exam, side: "R", view: "CC" }, png());
  const opinion = (e: { exam: string }) => ({ kind: "feedback", exam: e.exam, side: "R", agrees: true, conclusion: "cancer", basis: "biopsy" });
  await intake.sync(await caller(), sync([kept, deleted, opinion(deleted)]));
  await image(1, deleted);
  await image(2, kept);

  const answer = await intake.sync(await caller(), sync([{ kind: "deletion", exam: deleted.exam }, { kind: "deletion", exam: deleted.exam }]));
  assert.deepEqual(answer.deleted_exams, [deleted.exam]);
  assert.deepEqual((await (await db.exams()).find().toArray()).map((e) => e._id), [`${id}:${kept.exam}`]);
  assert.deepEqual((await (await db.images()).find().toArray()).map((i) => i.examId), [`${id}:${kept.exam}`]);
  assert.equal(await (await db.database()).collection("imageFiles.files").countDocuments(), 1);
  assert.ok(await (await db.audit()).findOne({ action: "Examen supprimé par l'hôpital", about: `${deleted.exam.slice(0, 8).toUpperCase()}, 1 images` }));

  // Sent again by a computer that had not heard of it: nothing is taken back.
  await intake.sync(await caller(), sync([deleted, opinion(deleted)]));
  await image(3, deleted);
  assert.equal(await (await db.exams()).countDocuments({ _id: `${id}:${deleted.exam}` }), 0);
  assert.equal(await (await db.images()).countDocuments({ examId: `${id}:${deleted.exam}` }), 0);
  // Another hospital does not hear of it.
  assert.deepEqual((await intake.sync(await (await connected("HGR Bukavu")).caller(), sync([]))).deleted_exams, []);
});

test("a signed release reaches the hospitals as it is", async () => {
  const { caller } = await connected();
  const signed = `TALAU1.${Buffer.from(JSON.stringify({ version: "1.2.0", files: {} })).toString("base64url")}.c2lnbmF0dXJl`;
  await assert.rejects(announceRelease("1.2", "", "", "Chef"), refused(/1\.2\.3/));
  for (const wrong of ["TALA1.a.b", "x", signed.replace("TALAU1", "TALAU2")]) {
    await assert.rejects(announceRelease("1.2.0", "", wrong, "Chef"), refused(/signée/));
  }
  await assert.rejects(announceRelease("1.3.0", "", signed, "Chef"), refused(/1\.3\.0/)); // another version's file
  await announceRelease("1.2.0", " Plus rapide ", `${signed}\n`, "Chef");
  const app = { version: "1.2.0", notes: "Plus rapide", manifest: signed };
  assert.deepEqual((await intake.sync(await caller(), sync([]))).release, app);
  assert.equal((await intake.sync(await caller(), sync([]))).model, null);
  // A model announced later does not hide the version of the app.
  const model = signed.replace("TALAU1", "TALAM1");
  await announceRelease("1.2.0", "Plus sensible", model, "Chef");
  const answer = await intake.sync(await caller(), sync([]));
  assert.deepEqual([answer.release, answer.model], [app, { version: "1.2.0", notes: "Plus sensible", manifest: model }]);
});
