import Link from "next/link";
import { redirect } from "next/navigation";
import { ActionForm } from "@/components/action-form.tsx";
import { Badge, Card, Field, Table } from "@/components/parts.tsx";
import { answer, text, type Answer } from "@/lib/action.ts";
import { hospitals, studies } from "@/lib/db.ts";
import { date } from "@/lib/format.ts";
import { operator } from "@/lib/session.ts";
import { openStudy } from "@/lib/studies.ts";

async function open(_: Answer, form: FormData) {
  "use server";
  const me = await operator("admin");
  return answer(async () => redirect(`/studies/${await openStudy(text(form, "hospital"), {
    name: text(form, "name"), start: text(form, "start"), end: text(form, "end"), protocol: text(form, "protocol"),
    target: Number(text(form, "target")), followUpMonths: Number(text(form, "follow_up")),
  }, me)}`));
}

export default async function Page() {
  const me = await operator();
  const [all, places] = await Promise.all([
    (await studies()).find().sort({ createdAt: -1 }).toArray(),
    (await hospitals()).find().sort({ name: 1 }).toArray(),
  ]);
  const name = new Map(places.map((h) => [h._id, h.name]));
  return (
    <>
      <h1>Études</h1>
      <Card note="Chaque examen de la période compte, avec ce que chaque sein s'est révélé être : les chiffres peuvent être publiés. Les médecins indiquent les résultats confirmés dans TALA Health.">
        <Table head={["Étude", "Hôpital", "Période", "État"]} empty="Aucune étude pour le moment." rows={all.map((s) => ({
          key: s._id,
          cells: [<Link key="a" href={`/studies/${s._id}`}>{s.name}</Link>, name.get(s.hospitalId) ?? "?", `${date(s.start)} – ${date(s.end)}`,
            s.closedAt ? <Badge key="s" kind="plain">Close</Badge> : <Badge key="s" kind="ok">En cours</Badge>],
        }))} />
      </Card>
      {me.role === "admin" && (
        <Card title="Ouvrir une étude" note="Tant qu'elle est en cours, l'hôpital ne peut pas changer de modèle : ses chiffres viennent d'un seul modèle et d'un seul seuil.">
          <ActionForm action={open} submit="Ouvrir">
            <label>Hôpital
              <select name="hospital" required>{places.map((h) => <option key={h._id} value={h._id}>{h.name}</option>)}</select>
            </label>
            <Field label="Nom" name="name" required maxLength={200} />
            <Field label="Premier jour" name="start" type="date" required />
            <Field label="Dernier jour" name="end" type="date" required />
            <label>Protocole : ce qui compte comme résultat confirmé, et le radiologue qui l'a écrit
              <textarea name="protocol" rows={4} maxLength={5000} required />
            </label>
            <Field label="Nombre d'examens visé" name="target" type="number" min={1} required />
            <Field label="Suivi, en mois, après lequel un sein sans cancer compte comme tel" name="follow_up" type="number" min={1} defaultValue={12} required />
          </ActionForm>
        </Card>
      )}
    </>
  );
}
