import { record, studies } from "@/lib/db.ts";
import { operator } from "@/lib/session.ts";
import { exportCsv } from "@/lib/studies.ts";

/** One line per breast, for an article or an authority. No patient: the exam's reference only. */
export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const me = await operator();
  const study = await (await studies()).findOne({ _id: (await params).id });
  if (!study) return new Response("Étude inconnue", { status: 404 });
  await record(me.name, "Étude exportée", study.name);
  return new Response(await exportCsv(study), {
    headers: { "Content-Type": "text/csv; charset=utf-8", "Content-Disposition": `attachment; filename="etude-${study.start}.csv"` },
  });
}
