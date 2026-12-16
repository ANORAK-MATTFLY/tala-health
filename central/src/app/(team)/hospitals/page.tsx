import Link from "next/link";
import { redirect } from "next/navigation";
import { ActionForm } from "@/components/action-form.tsx";
import { Card, Field, Table } from "@/components/parts.tsx";
import { answer, text, type Answer } from "@/lib/action.ts";
import { hospitals, installations, licences } from "@/lib/db.ts";
import { ago, date } from "@/lib/format.ts";
import { createHospital } from "@/lib/hospitals.ts";
import { operator } from "@/lib/session.ts";

async function add(_: Answer, form: FormData) {
  "use server";
  const me = await operator("admin");
  return answer(async () => redirect(`/hospitals/${await createHospital(text(form, "name"), text(form, "city"), text(form, "contact"), me)}`));
}

export default async function Page() {
  const me = await operator();
  const [all, connected, issued] = await Promise.all([
    (await hospitals()).find().sort({ name: 1 }).toArray(),
    (await installations()).find({ revoked: false }).sort({ lastSeenAt: 1 }).toArray(),
    (await licences()).find().sort({ createdAt: 1 }).toArray(),
  ]);
  const seen = new Map(connected.map((i) => [i.hospitalId, i.lastSeenAt]));
  const licence = new Map(issued.map((l) => [l.hospitalId, l]));
  return (
    <>
      <h1>Hôpitaux</h1>
      <Card>
        <Table head={["Nom", "Ville", "Dernier contact", "Licence"]} empty="Aucun hôpital pour le moment." rows={all.map((h) => ({
          key: h._id,
          cells: [<Link key="a" href={`/hospitals/${h._id}`}>{h.name}</Link>, h.city, seen.has(h._id) ? ago(seen.get(h._id)!) : "Pas connecté",
            licence.has(h._id) ? `jusqu'au ${date(licence.get(h._id)!.expires)}` : "Aucune"],
        }))} />
      </Card>
      {me.role === "admin" && (
        <Card title="Nouvel hôpital">
          <ActionForm action={add} submit="Créer">
            <Field label="Nom" name="name" required maxLength={200} />
            <Field label="Ville" name="city" maxLength={200} />
            <Field label="Personne à contacter (nom, téléphone)" name="contact" maxLength={500} />
          </ActionForm>
        </Card>
      )}
    </>
  );
}
