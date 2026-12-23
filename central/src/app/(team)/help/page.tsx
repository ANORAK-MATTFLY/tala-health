import { revalidatePath } from "next/cache";
import { ActionForm } from "@/components/action-form.tsx";
import { Badge, Card } from "@/components/parts.tsx";
import { answer, text, type Answer } from "@/lib/action.ts";
import { helpRequests, hospitals, type HelpRequest } from "@/lib/db.ts";
import { dateTime } from "@/lib/format.ts";
import { answerHelp, MAX_ANSWER } from "@/lib/help.ts";
import { operator } from "@/lib/session.ts";

async function reply(_: Answer, form: FormData) {
  "use server";
  const me = await operator("admin", "reviewer");
  return answer(async () => {
    await answerHelp(text(form, "id"), text(form, "answer"), me.name);
    revalidatePath("/help");
    return { done: "Envoyée : l'hôpital la verra à sa prochaine connexion à TALA Central." };
  });
}

export default async function Page() {
  const me = await operator();
  const collection = await helpRequests();
  const [waiting, answered, all] = await Promise.all([
    collection.find({ answeredAt: null }).sort({ receivedAt: 1 }).toArray(),
    collection.find({ answeredAt: { $ne: null } }).sort({ answeredAt: -1 }).limit(50).toArray(),
    (await hospitals()).find({}, { projection: { name: 1 } }).toArray(),
  ]);
  const names = new Map(all.map((h) => [h._id, h.name]));
  const canAnswer = me.role !== "viewer";
  const show = (h: HelpRequest) => (
    <article key={h._id} style={{ borderTop: "1px solid var(--border)", padding: "14px 0" }}>
      <p>
        <strong>{names.get(h.hospitalId) ?? "Hôpital supprimé"}</strong> · {h.author || "Sans nom"} · {dateTime(h.receivedAt)}
        {" "}{h.answeredAt ? <Badge kind="ok">Répondue</Badge> : <Badge kind="warn">En attente</Badge>}
      </p>
      <p style={{ whiteSpace: "pre-wrap" }}>{h.message}</p>
      {h.logs && (
        <details>
          <summary>Journal technique de l&apos;ordinateur ({Math.ceil(h.logs.length / 1000)} Ko)</summary>
          <pre style={{ whiteSpace: "pre-wrap", maxHeight: 400, overflow: "auto", fontSize: 12 }}>{h.logs}</pre>
        </details>
      )}
      {h.answeredAt && (
        <p style={{ whiteSpace: "pre-wrap" }}>
          <span className="note">Réponse de {h.answeredBy}, {dateTime(h.answeredAt)} :</span>{"\n"}{h.answer}
        </p>
      )}
      {canAnswer && (
        <ActionForm action={reply} submit={h.answeredAt ? "Remplacer la réponse" : "Répondre"} kind={h.answeredAt ? "quiet" : "primary"}>
          <input type="hidden" name="id" value={h._id} />
          <label>{h.answeredAt ? "Nouvelle réponse" : "Réponse"}<textarea name="answer" rows={4} maxLength={MAX_ANSWER} required /></label>
        </ActionForm>
      )}
    </article>
  );
  return (
    <>
      <h1>Demandes d&apos;aide</h1>
      <Card title={`En attente (${waiting.length})`}
        note="Écrites par un administrateur d'un hôpital, depuis l'application. La réponse s'y affiche après sa prochaine connexion à TALA Central.">
        {waiting.length ? waiting.map(show) : <p>Aucune.</p>}
      </Card>
      <Card title="Répondues" note="Les 50 dernières.">
        {answered.length ? answered.map(show) : <p>Aucune.</p>}
      </Card>
    </>
  );
}
