import { revalidatePath } from "next/cache";
import { ActionForm } from "@/components/action-form.tsx";
import { Card, Field, Table } from "@/components/parts.tsx";
import { answer, text, type Answer } from "@/lib/action.ts";
import { record, Refused, releases } from "@/lib/db.ts";
import { date } from "@/lib/format.ts";
import { operator } from "@/lib/session.ts";

async function announce(_: Answer, form: FormData) {
  "use server";
  const me = await operator("admin");
  return answer(async () => {
    const version = text(form, "version").trim();
    if (!/^\d+\.\d+\.\d+$/.test(version)) throw new Refused("Une version s'écrit 1.2.3.");
    await (await releases()).updateOne({ _id: version }, { $set: { notes: text(form, "notes").trim().slice(0, 1000), createdAt: new Date() } }, { upsert: true });
    await record(me.name, "Version annoncée", version);
    revalidatePath("/releases");
  });
}

export default async function Page() {
  await operator("admin");
  const all = await (await releases()).find().sort({ createdAt: -1 }).toArray();
  return (
    <>
      <h1>Versions</h1>
      <Card title="Annoncer une version" note="Les administrateurs des hôpitaux voient qu'elle existe. Rien n'est installé à leur place.">
        <ActionForm action={announce} submit="Annoncer">
          <Field label="Version" name="version" placeholder="1.2.3" required />
          <label>Ce qui change, en une ou deux phrases<textarea name="notes" rows={3} maxLength={1000} /></label>
        </ActionForm>
      </Card>
      <Card title="Annoncées">
        <Table head={["Version", "Date", "Ce qui change"]} empty="Aucune." rows={all.map((r) => ({ key: r._id, cells: [r._id, date(r.createdAt), r.notes] }))} />
      </Card>
    </>
  );
}
