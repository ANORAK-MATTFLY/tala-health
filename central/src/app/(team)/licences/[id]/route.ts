import { licences } from "@/lib/db.ts";
import { operator } from "@/lib/session.ts";

/** The licence file, for a hospital without internet. */
export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  await operator("admin");
  const licence = await (await licences()).findOne({ _id: (await params).id });
  if (!licence) return new Response("Licence inconnue", { status: 404 });
  return new Response(licence.file, {
    headers: { "Content-Type": "application/octet-stream", "Content-Disposition": `attachment; filename="licence-${licence.expires}.talalicence"` },
  });
}
