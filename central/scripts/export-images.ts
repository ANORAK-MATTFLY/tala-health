/** Approved images and what is known of them, for training: pnpm export-images <empty folder>. */
import { createHash } from "node:crypto";
import { mkdirSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { disconnect, exams, images, record } from "../src/lib/db.ts";
import { readImage } from "../src/lib/training.ts";

const folder = process.argv[2];
if (!folder) {
  console.error("pnpm export-images <empty folder>");
  process.exit(1);
}
mkdirSync(folder, { recursive: true, mode: 0o700 });
if (readdirSync(folder).length) throw new Error(`${folder} is not empty`);

const short = (id: string) => createHash("sha256").update(id).digest("hex").slice(0, 16);
const lines = ["file,hospital,exam,side,view,conclusion,basis,doctor_agrees,model,score,flagged"];
for await (const image of (await images()).find({ state: "approved" })) {
  const exam = await (await exams()).findOne({ _id: image.examId });
  const breast = exam?.breasts?.find((b) => b.side === image.side);
  const opinion = exam?.feedback?.[image.side];
  const file = `${short(image._id)}.png`;
  writeFileSync(join(folder, file), await readImage(image), { mode: 0o600 });
  lines.push([file, short(image.hospitalId), short(image.examId), image.side, image.view, opinion?.conclusion, opinion?.basis,
    opinion?.agrees, exam?.model, breast?.score, breast?.flagged].map((value) => value ?? "").join(","));
}
writeFileSync(join(folder, "labels.csv"), lines.join("\n") + "\n", { mode: 0o600 });
await record("Serveur", `Images exportées : ${lines.length - 1}`, folder);
console.log(`${lines.length - 1} images in ${folder}. They are no longer encrypted: protect this folder.`);
await disconnect();
