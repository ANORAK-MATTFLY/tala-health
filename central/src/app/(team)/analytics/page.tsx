import Link from "next/link";
import { Badge, Card, period, Periods, Table, Tile } from "@/components/parts.tsx";
import { WeeklyChart } from "@/components/weekly-chart.tsx";
import { byHospital, byModel, opinions, totals, weekly } from "@/lib/analytics.ts";
import { hospitals } from "@/lib/db.ts";
import { number, percent } from "@/lib/format.ts";
import { operator } from "@/lib/session.ts";

export default async function Page({ searchParams }: PageProps<"/analytics">) {
  await operator();
  const days = period((await searchParams).jours);
  const scope = { days };
  const [sum, weeks, perHospital, perModel, opinion, all] = await Promise.all([
    totals(scope), weekly(scope), byHospital(scope), byModel(scope), opinions(scope), (await hospitals()).find().toArray(),
  ]);
  const names = new Map(all.map((h) => [h._id, h.name]));
  const link = (id: string) => <Link key="h" href={`/hospitals/${id}`}>{names.get(id) ?? id}</Link>;
  return (
    <>
      <h1>Analyses</h1>
      <Periods days={days} path="/analytics" />
      <div className="tiles">
        <Tile label="Examens" value={number(sum.exams)} />
        <Tile label="Seins analysés" value={number(sum.breasts)} />
        <Tile label="Signalés suspects" value={percent(sum.flagged, sum.breasts)} />
        <Tile label="Durée moyenne" value={sum.seconds === null ? "–" : `${number(Math.round(sum.seconds))} s`} />
      </div>
      <Card title="Examens par semaine"><WeeklyChart weeks={weeks} /></Card>
      <Card title="Par hôpital">
        <Table head={["Hôpital", "Examens", "Seins", "Signalés suspects", "Durée moyenne"]} empty="Aucun examen sur cette période."
          rows={perHospital.map((r) => ({ key: r._id, cells: [link(r._id), number(r.exams), number(r.breasts), percent(r.flagged, r.breasts), r.seconds === null ? "–" : `${number(Math.round(r.seconds))} s`] }))} />
      </Card>
      <Card title="Ce que disent les médecins"
        note="Les médecins choisissent les examens qu'ils commentent : ces chiffres aident à repérer un problème, mais ne mesurent pas la fiabilité du modèle.">
        <div className="tiles">
          <Tile label="D'accord avec le résultat" value={percent(opinion.agrees, opinion.given)} note={`${number(opinion.given)} avis`} />
          <Tile label="Cancers confirmés que l'outil avait signalés" value={percent(opinion.cancersFlagged, opinion.cancers)} note={`${number(opinion.cancersFlagged)} sur ${number(opinion.cancers)}`} />
          <Tile label="Seins sans cancer signalés à tort" value={percent(opinion.healthyFlagged, opinion.healthy)} note={`${number(opinion.healthyFlagged)} sur ${number(opinion.healthy)}`} />
        </div>
      </Card>
      <Card title="Le modèle dans chaque hôpital"
        note="Un même modèle devrait signaler une part semblable de seins partout. Un écart peut venir du mammographe, des images ou des patientes examinées : à vérifier.">
        <Table head={["Modèle", "Seuil", "Hôpital", "Seins", "Signalés suspects", ""]} empty="Aucun examen sur cette période."
          rows={perModel.map((r) => ({
            key: JSON.stringify(r._id),
            cells: [r._id.model, r._id.threshold.toLocaleString("fr-FR", { maximumFractionDigits: 3 }), link(r._id.hospitalId), number(r.breasts),
              percent(r.flagged, r.breasts), r.unusual ? <Badge key="b" kind="warn">Écart inhabituel</Badge> : ""],
          }))} />
      </Card>
    </>
  );
}
