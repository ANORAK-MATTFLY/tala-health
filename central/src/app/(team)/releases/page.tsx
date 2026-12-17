import { revalidatePath } from "next/cache";
import { ActionForm } from "@/components/action-form.tsx";
import { Card, Field, Table } from "@/components/parts.tsx";
import { answer, text, type Answer } from "@/lib/action.ts";
import { releases } from "@/lib/db.ts";
import { date } from "@/lib/format.ts";
import { announceRelease } from "@/lib/releases.ts";
import { operator } from "@/lib/session.ts";

async function announce(_: Answer, form: FormData) {
  "use server";
  const me = await operator("admin");
  return answer(async () => {
    const file = form.get("manifest");
    await announceRelease(text(form, "version"), text(form, "notes"), file instanceof File ? await file.text() : "", me.name);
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
          <Field label="Fichier signé (.talaupdate). Sans lui, les hôpitaux savent seulement que la version existe" name="manifest" type="file" accept=".talaupdate" />
        </ActionForm>
      </Card>
      <Card title="Annoncées">
        <Table head={["Version", "Date", "Ce qui change", "Téléchargeable"]} empty="Aucune." rows={all.map((r) => ({ key: r._id, cells: [r._id, date(r.createdAt), r.notes, r.manifest ? "Oui" : "Non"] }))} />
      </Card>
    </>
  );
}
