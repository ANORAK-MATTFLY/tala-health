import { Card, Table } from "@/components/parts.tsx";
import { audit } from "@/lib/db.ts";
import { dateTime } from "@/lib/format.ts";
import { operator } from "@/lib/session.ts";

export default async function Page() {
  await operator("admin");
  const lines = await (await audit()).find().sort({ at: -1 }).limit(500).toArray();
  return (
    <>
      <h1>Journal</h1>
      <Card note="Les 500 dernières actions.">
        <Table head={["Date", "Qui", "Action", "Détail"]} empty="Rien pour le moment."
          rows={lines.map((l) => ({ key: String(l._id), cells: [dateTime(l.at), l.who, l.action, l.about] }))} />
      </Card>
    </>
  );
}
