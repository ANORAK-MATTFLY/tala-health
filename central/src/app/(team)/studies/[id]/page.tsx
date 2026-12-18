import { revalidatePath } from "next/cache";
import { notFound } from "next/navigation";
import { ActionForm } from "@/components/action-form.tsx";
import { Badge, Card, Table, Tile } from "@/components/parts.tsx";
import { answer, type Answer } from "@/lib/action.ts";
import { hospitals, studies } from "@/lib/db.ts";
import { date, number } from "@/lib/format.ts";
import { operator } from "@/lib/session.ts";
import { closeStudy, results, type Share } from "@/lib/studies.ts";

const shown = (s: Share | null) =>
  s ? `${Math.round(100 * s.part / s.whole)} % (${s.part} sur ${s.whole} ; entre ${Math.round(100 * s.low)} et ${Math.round(100 * s.high)} %)` : "–";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const me = await operator();
  const { id } = await params;
  const study = await (await studies()).findOne({ _id: id });
  if (!study) notFound();
  const [hospital, found] = await Promise.all([(await hospitals()).findOne({ _id: study.hospitalId }), results(study)]);

  async function close(_: Answer) {
    "use server";
    const by = await operator("admin");
    return answer(async () => { await closeStudy(id, by); revalidatePath(`/studies/${id}`); });
  }

  return (
    <>
      <h1>{study.name}</h1>
      <p className="note">
        {hospital?.name} · du {date(study.start)} au {date(study.end)} · suivi de {study.followUpMonths} mois · ouverte par {study.createdBy}{" "}
        {study.closedAt ? <Badge kind="plain">{`Close le ${date(study.closedAt)}`}</Badge> : <Badge kind="ok">En cours</Badge>}
      </p>
      <div className="tiles">
        <Tile label="Examens" value={`${number(found.exams)} / ${number(study.target)}`} note="de la période, avec le modèle de l'étude" />
        <Tile label="Résultats manquants" value={number(found.missing)} />
        <Tile label="Laissés hors de l'étude" value={number(found.excluded.reduce((n, e) => n + e.count, 0))} />
      </div>
      <Card title="Ce que le modèle a trouvé" note="Par sein, sur les résultats confirmés reçus. La marge est l'intervalle de confiance à 95 %.">
        <Table head={["", ""]} empty="" rows={[
          { key: "s", cells: ["Cancers signalés (sensibilité)", shown(found.sensitivity)] },
          { key: "f", cells: ["Seins sans cancer signalés à tort", shown(found.falseAlarms)] },
          { key: "m", cells: ["Modèle et seuil de l'étude", found.lock ? `${found.lock.model}, seuil ${found.lock.threshold}` : "Aucun examen encore"] },
        ]} />
        {found.apart > 0 && <p><Badge kind="warn">{`${found.apart} examens faits avec un autre modèle ou seuil : non comptés`}</Badge></p>}
        {found.missing > 0 && <p className="note">Tant que des résultats manquent, ces chiffres peuvent encore changer.</p>}
        <p><a href={`/studies/${id}/export`}>Télécharger les données (CSV, sans aucun nom)</a></p>
      </Card>
      <Card title="Pourquoi des examens sont laissés hors de l'étude">
        <Table head={["Raison", "Examens"]} empty="Aucun." rows={found.excluded.map((e) => ({ key: e.reason, cells: [e.reason, e.count] }))} />
      </Card>
      <Card title="Protocole"><p style={{ whiteSpace: "pre-wrap" }}>{study.protocol}</p></Card>
      {me.role === "admin" && !study.closedAt && (
        <Card title="Clore l'étude" note="Les résultats ne sont plus pris, et l'hôpital peut de nouveau changer de modèle.">
          <ActionForm action={close} submit="Clore l'étude" kind="danger" confirm="Clore cette étude ? Ce ne peut pas être annulé." />
        </Card>
      )}
    </>
  );
}
