import { revalidatePath } from "next/cache";
import { ActionForm } from "@/components/action-form.tsx";
import { Card, Field, Tile } from "@/components/parts.tsx";
import { answer, text, type Answer } from "@/lib/action.ts";
import { hospitals, images, Refused } from "@/lib/db.ts";
import { date, number } from "@/lib/format.ts";
import { operator } from "@/lib/session.ts";
import { review, withdraw } from "@/lib/training.ts";

async function decide(approved: boolean, _: Answer, form: FormData) {
  "use server";
  const me = await operator("admin", "reviewer");
  return answer(async () => { await review(text(form, "image"), approved === true, me); revalidatePath("/images"); });
}

async function withdrawExam(_: Answer, form: FormData) {
  "use server";
  const me = await operator("admin", "reviewer");
  return answer(async () => {
    const reference = text(form, "exam").trim().toLowerCase().replace(/[^0-9a-f]/g, "");
    if (reference.length !== 32) throw new Refused("La référence d'un examen a 32 lettres et chiffres.");
    const found = await (await images()).findOne({ examId: { $regex: `:${reference}$` } });
    if (!found) throw new Refused("Aucune image n'a cette référence.");
    const count = await withdraw({ examId: found.examId }, me, `examen ${reference}`);
    revalidatePath("/images");
    return { done: `${count} images supprimées.` };
  });
}

export default async function Page() {
  await operator("admin", "reviewer");
  const collection = await images();
  const [waiting, pending, approved, all] = await Promise.all([
    collection.find({ state: "pending" }).sort({ receivedAt: 1 }).limit(12).toArray(), collection.countDocuments({ state: "pending" }),
    collection.countDocuments({ state: "approved" }), (await hospitals()).find().toArray(),
  ]);
  const names = new Map(all.map((h) => [h._id, h.name]));
  return (
    <>
      <h1>Images</h1>
      <div className="tiles">
        <Tile label="À relire" value={number(pending)} />
        <Tile label="Acceptées pour l'entraînement" value={number(approved)} />
      </div>
      <Card title="À relire" note="Acceptez une image seulement si on n'y voit aucun nom, numéro, date ou autre texte. Une image refusée est supprimée tout de suite.">
        {waiting.length ? (
          <div className="images">
            {waiting.map((image) => (
              <article key={image._id}>
                <img src={`/images/${encodeURIComponent(image._id)}`} alt={`Mammographie, sein ${image.side === "R" ? "droit" : "gauche"}, vue ${image.view}`} />
                <div>
                  <span>{names.get(image.hospitalId)}<br /><span className="note">Sein {image.side === "R" ? "droit" : "gauche"}, {image.view}, reçue le {date(image.receivedAt)}</span></span>
                  <span className="inline">
                    <ActionForm action={decide.bind(null, true)} submit="Accepter" kind="quiet" inline><input type="hidden" name="image" value={image._id} /></ActionForm>
                    <ActionForm action={decide.bind(null, false)} submit="Refuser" kind="danger" inline><input type="hidden" name="image" value={image._id} /></ActionForm>
                  </span>
                </div>
              </article>
            ))}
          </div>
        ) : <p className="note">Aucune image à relire.</p>}
      </Card>
      <Card title="Retirer les images d'un examen" note="Quand une patiente change d'avis : l'hôpital donne la référence affichée après l'envoi.">
        <ActionForm action={withdrawExam} submit="Supprimer ces images" kind="danger" confirm="Supprimer définitivement les images de cet examen ?">
          <Field label="Référence de l'examen" name="exam" required />
        </ActionForm>
      </Card>
    </>
  );
}
