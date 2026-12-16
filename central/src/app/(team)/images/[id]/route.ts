import { images } from "@/lib/db.ts";
import { operator } from "@/lib/session.ts";
import { readImage } from "@/lib/training.ts";

export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  await operator("admin", "reviewer");
  const image = await (await images()).findOne({ _id: decodeURIComponent((await params).id), state: { $ne: "rejected" } });
  if (!image) return new Response("Image inconnue", { status: 404 });
  return new Response(new Uint8Array(await readImage(image)), { headers: { "Content-Type": "image/png", "Cache-Control": "no-store" } });
}
