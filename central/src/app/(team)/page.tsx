import Link from "next/link";
import { Badge, Card, Table, Tile } from "@/components/parts.tsx";
import { WeeklyChart } from "@/components/weekly-chart.tsx";
import { totals, weekly } from "@/lib/analytics.ts";
import { concerns } from "@/lib/attention.ts";
import { hospitals, images } from "@/lib/db.ts";
import { number, percent } from "@/lib/format.ts";
import { operator } from "@/lib/session.ts";

export default async function Page() {
  await operator();
  const scope = { days: 90 };
  const [sum, weeks, found, count, waiting] = await Promise.all([
    totals(scope), weekly(scope), concerns(), (await hospitals()).countDocuments(), (await images()).countDocuments({ state: "pending" }),
  ]);
  return (
    <>
      <h1>Vue d'ensemble</h1>
      <div className="tiles">
        <Tile label="Hôpitaux" value={number(count)} />
        <Tile label="Examens analysés" value={number(sum.exams)} note="90 derniers jours" />
        <Tile label="Seins signalés suspects" value={percent(sum.flagged, sum.breasts)} note={`${number(sum.flagged)} sur ${number(sum.breasts)}`} />
        <Tile label="Images à relire" value={number(waiting)} />
      </div>
      <Card title="Examens par semaine, tous les hôpitaux"><WeeklyChart weeks={weeks} /></Card>
      <Card title="À surveiller">
        <Table head={["Hôpital", "", ""]} empty="Rien à signaler." rows={found.map((c, i) => ({
          key: String(i),
          cells: [<Link key="a" href={`/hospitals/${c.hospital._id}`}>{c.hospital.name}</Link>, c.text,
            <Badge key="b" kind={c.serious ? "bad" : "warn"}>{c.serious ? "Important" : "À voir"}</Badge>],
        }))} />
      </Card>
    </>
  );
}
