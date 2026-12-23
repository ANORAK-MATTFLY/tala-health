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
const attention = await import("../src/lib/attention.ts");
const studies = await import("../src/lib/studies.ts");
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

test("each computer is known, also behind a hospital server, and a slow or outdated one is reported", async () => {
  const { id, caller } = await connected();
  const desk = (n: number, more: object = {}) => ({
    kind: "computer", computer: n.toString(16).padStart(32, "0"), version: "1.2.0", system: "Windows-10", memory_gb: 8, seconds: 24.5, ...more,
  });
  await intake.sync(await caller(), sync([desk(1), desk(2, { version: "1.1.0", seconds: 140, memory_gb: null }), desk(3, { computer: "x" })]));
  await intake.sync(await caller(), sync([desk(1, { seconds: 30 })])); // the same computer, later
  const known = await (await db.computers()).find({ hospitalId: id }).sort({ _id: 1 }).toArray();
  assert.deepEqual(known.map((c) => [c._id.slice(-1), c.version, c.seconds, c.memoryGb]), [["1", "1.2.0", 30, 8], ["2", "1.1.0", 140, null]]);

  // A computer used alone describes itself in its own sync.
  const alone = await connected("HGR Bukavu");
  await intake.sync(await alone.caller(), { version: "1.2.0", kind: "computer", items: [],
    status: { system: "macOS-15", computer: "f".repeat(32), memory_gb: 16, seconds: 12 } });
  assert.equal((await (await db.computers()).findOne({ hospitalId: alone.id }))?.memoryGb, 16);

  await announceRelease("1.2.0", "", "", "Chef");
  await announceRelease("9.9.9", "", `TALAM1.${Buffer.from('{"version":"9.9.9","files":{}}').toString("base64url")}.c2lnbg`, "Chef");
  const said = (await attention.concerns()).filter((c) => c.hospital._id === id).map((c) => c.text);
  assert.ok(said.includes(`Poste ${"0".repeat(8)} lent : 140 s par analyse`), said.join(" | "));
  assert.ok(said.includes(`Poste ${"0".repeat(8)} en version 1.1.0 au lieu de 1.2.0`), said.join(" | "));
  assert.ok(!said.some((t) => t.includes("9.9.9")), "a model's version is not the app's");
});

test("a study counts every exam of its dates, with its outcome, and its figures have margins", async () => {
  const { id, by, caller } = await connected();
  const fields = { name: "Pilote", start: "2026-01-01", end: "2026-12-31", protocol: "Biopsie, ou suivi de 12 mois (Dr Lukusa)", target: 300, followUpMonths: 12 };
  await assert.rejects(studies.openStudy(id, { ...fields, end: "2025-01-01" }, by), refused(/date/));
  await assert.rejects(studies.openStudy(id, { ...fields, protocol: " " }, by), refused(/protocole/));
  const study = await studies.openStudy(id, fields, by);
  await assert.rejects(studies.openStudy(id, fields, by), refused(/déjà/));
  assert.deepEqual((await intake.sync(await caller(), sync([]))).study,
    { id: study, name: "Pilote", start: "2026-01-01", end: "2026-12-31", follow_up_months: 12 });

  const day = (n: number, d: string, more: object = {}) => exam(n, { day: d, ...more });
  const result = (n: number, outcome: object) => ({ kind: "outcome", exam: exam(n).exam, study, ...outcome });
  await intake.sync(await caller(), sync([
    day(1, "2026-02-01"), day(2, "2026-02-02"), day(3, "2026-02-03"), day(4, "2026-02-04"),
    day(5, "2026-02-05", { threshold: 0.5 }), // another threshold: apart
    day(6, "2025-12-31"), // before the study
    result(1, { breasts: { R: "cancer", L: "no_cancer_followup" } }), // R flagged: caught; L not flagged
    result(2, { breasts: { R: "benign", L: "cancer" } }), // R flagged: false alarm; L not flagged: missed
    result(3, { excluded: "Perdue de vue" }),
    result(4, { breasts: { R: "cancer" }, excluded: "les deux" }), // refused: one or the other
  ]));
  const found = await studies.results((await (await db.studies()).findOne({ _id: study }))!);
  assert.deepEqual([found.exams, found.apart, found.missing], [4, 1, 1]);
  assert.deepEqual(found.excluded, [{ reason: "Perdue de vue", count: 1 }]);
  assert.deepEqual([found.sensitivity?.part, found.sensitivity?.whole, found.falseAlarms?.part, found.falseAlarms?.whole], [1, 2, 1, 2]);
  assert.deepEqual(found.lock, { model: "mammo-clip", threshold: 0.42 });
  const margin = studies.share(5, 10)!;
  assert.deepEqual([margin.low.toFixed(3), margin.high.toFixed(3)], ["0.237", "0.763"]);

  const csv = await studies.exportCsv((await (await db.studies()).findOne({ _id: study }))!);
  assert.equal(csv.split("\n")[0], "exam,day,side,score,flagged,outcome,excluded,model,threshold");
  assert.equal(csv.trim().split("\n").length, 1 + 4 * 2);
  assert.ok(csv.includes(`"${exam(1).exam.slice(0, 8).toUpperCase()}","2026-02-01","R","0.7","true","cancer"`), csv);

  await studies.closeStudy(study, by);
  await assert.rejects(studies.closeStudy(study, by), refused(/déjà/));
  assert.equal((await intake.sync(await caller(), sync([]))).study, null);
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

test("a request for help is kept once, answered by the team, and the answer goes back to its hospital only", async () => {
  const { caller } = await connected();
  const other = await connected("HGR Uvira");
  const request = "b".repeat(32);
  const help = (more: object = {}) => ({ kind: "help", request, author: "Dr Kabila", message: "Le serveur ne démarre plus.", logs: "ligne 1", ...more });
  const first = await intake.sync(await caller(), sync([help(), help(), help({ message: "" }), help({ logs: "x".repeat(60_001) })]));
  assert.equal(first.refused, 2);
  assert.deepEqual(first.answers, []);
  const kept = await (await db.helpRequests()).find().toArray();
  assert.equal(kept.length, 1);
  assert.equal(kept[0]!.logs, "ligne 1");

  const { answerHelp } = await import("../src/lib/help.ts");
  await assert.rejects(answerHelp(kept[0]!._id, "  ", "Ana"), refused(/Écrivez la réponse/));
  await answerHelp(kept[0]!._id, "Redémarrez l'ordinateur, puis réessayez.", "Ana");
  const answers = (await intake.sync(await caller(), sync([]))).answers;
  assert.equal(answers.length, 1);
  assert.equal(answers[0]!.request, request);
  assert.equal(answers[0]!.text, "Redémarrez l'ordinateur, puis réessayez.");
  assert.deepEqual((await intake.sync(await other.caller(), sync([]))).answers, []);
});
