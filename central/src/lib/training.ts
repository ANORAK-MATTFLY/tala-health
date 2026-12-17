/** Images for training: read, reviewed by a person, or deleted. */
import { decrypt } from "./crypto.ts";
import { imageFiles, images, record, Refused, type Operator, type TrainingImage } from "./db.ts";

export async function readImage(image: TrainingImage): Promise<Buffer> {
  const parts: Buffer[] = [];
  for await (const part of (await imageFiles()).openDownloadStreamByName(image.file)) parts.push(part as Buffer);
  return decrypt(Buffer.concat(parts), "images");
}

/** Nothing is used for training before someone has checked that it names nobody. A rejected image is deleted. */
export async function review(id: string, approved: boolean, by: Operator) {
  const image = await (await images()).findOneAndUpdate({ _id: id, state: "pending" },
    { $set: { state: approved ? "approved" : "rejected", reviewedBy: by.name } });
  if (!image) throw new Refused("Cette image a déjà été relue.");
  if (!approved) await deleteFile(image.file);
  await record(by.name, approved ? "Image acceptée" : "Image refusée et supprimée", id);
}

/** When a hospital or a patient changes their mind. */
export async function withdraw(filter: { hospitalId: string } | { examId: string }, by: Operator, about: string): Promise<number> {
  const count = await removeImages(filter);
  await record(by.name, `Images retirées : ${count}`, about);
  return count;
}

/** The images and their files. Returns how many. */
export async function removeImages(filter: { hospitalId: string } | { examId: string }): Promise<number> {
  const found = await (await images()).find(filter).toArray();
  for (const image of found) {
    if (image.state !== "rejected") await deleteFile(image.file);
    await (await images()).deleteOne({ _id: image._id });
  }
  return found.length;
}

async function deleteFile(name: string) {
  const files = await imageFiles();
  for await (const file of files.find({ filename: name })) await files.delete(file._id);
}
