import { revalidatePath } from "next/cache";
import { ActionForm } from "@/components/action-form.tsx";
import { Badge, Card, Field, Table } from "@/components/parts.tsx";
import { answer, text, type Answer } from "@/lib/action.ts";
import { operators, type OperatorRole } from "@/lib/db.ts";
import { mailState, writeTo } from "@/lib/mail.ts";
import { dateTime } from "@/lib/format.ts";
import { createOperator, resetAccess, ROLES, updateOperator } from "@/lib/operators.ts";
import { operator } from "@/lib/session.ts";

const ONCE = "Mot de passe provisoire, affiché une seule fois. Transmettez-le par un moyen sûr :";

async function add(_: Answer, form: FormData) {
  "use server";
  const me = await operator("admin");
  return answer(async () => {
    const secret = await createOperator(text(form, "email"), text(form, "name"), text(form, "role") as OperatorRole, me.name);
    revalidatePath("/team");
    return { done: ONCE, secret };
  });
}

async function change(_: Answer, form: FormData) {
  "use server";
  const me = await operator("admin");
  return answer(async () => {
    const id = text(form, "id");
    const what = text(form, "what");
    if (what === "reset") return { done: ONCE, secret: await resetAccess(id, me.name) };
    if (what === "close" || what === "open") await updateOperator(id, { active: what === "open" }, me);
    else await updateOperator(id, { role: what as OperatorRole }, me);
    revalidatePath("/team");
  });
}

async function tryMail() {
  "use server";
  const me = await operator("admin");
  return answer(async () => {
    await writeTo([me.email], "essai", "Les e-mails de TALA Central fonctionnent.");
    return { done: `Envoyé à ${me.email}. S'il n'arrive pas, rechargez cette page : elle dira pourquoi.` };
  });
}

export default async function Page() {
  const me = await operator("admin");
  const mail = await mailState();
  const all = await (await operators()).find().sort({ name: 1 }).toArray();
  const roles = Object.entries(ROLES) as [OperatorRole, string][];
  return (
    <>
      <h1>Équipe</h1>
      <Card note="Les comptes de l'équipe TALA. Ceux des médecins restent dans leur hôpital.">
        <Table head={["Nom", "Adresse", "Rôle", "", "Modifier"]} empty="" rows={all.map((o) => ({
          key: o._id,
          cells: [o.name, o.email, ROLES[o.role], o.active ? "" : <Badge key="b" kind="plain">Fermé</Badge>,
            o._id === me._id ? "Vous" : (
              <ActionForm key="f" action={change} submit="Appliquer" kind="quiet" inline confirm={`Modifier le compte de ${o.name} ?`}>
                <input type="hidden" name="id" value={o._id} />
                <select name="what" aria-label={`Modifier ${o.name}`}>
                  {roles.filter(([role]) => role !== o.role).map(([role, label]) => <option key={role} value={role}>Passer {label.toLowerCase()}</option>)}
                  <option value="reset">Réinitialiser l'accès</option>
                  <option value={o.active ? "close" : "open"}>{o.active ? "Fermer le compte" : "Rouvrir le compte"}</option>
                </select>
              </ActionForm>
            )],
        }))} />
      </Card>
      <Card title="E-mails"
        note="Les administrateurs reçoivent un message quand un hôpital ne donne plus de nouvelles, qu'une sauvegarde échoue, qu'une licence se termine, ou qu'un compte de l'équipe change ou est bloqué.">
        {mail.configured ? (
          <>
            <p>
              <Badge kind={mail.problem ? "bad" : "ok"}>{mail.problem ? "Échec" : "Activés"}</Badge>{" "}
              {mail.last ? `Dernier envoi : ${dateTime(mail.last.sentAt!)}.` : "Aucun envoi pour le moment."}
              {mail.waiting > 0 && ` En attente : ${mail.waiting}.`}
            </p>
            {mail.problem && <div className="problem"><span aria-hidden>!</span><strong>{mail.problem}</strong></div>}
            <ActionForm action={tryMail} submit="M'envoyer un e-mail d'essai" kind="quiet" />
          </>
        ) : <p><Badge kind="warn">Pas configurés</Badge> Indiquez SMTP_URL et MAIL_FROM dans le fichier .env du serveur : voir central/README.md.</p>}
      </Card>
      <Card title="Nouveau compte" note="Administrateur : tout. Relecteur d'images : chiffres et images. Lecteur : chiffres seulement.">
        <ActionForm action={add} submit="Créer">
          <Field label="Nom" name="name" required />
          <Field label="Adresse e-mail" name="email" type="email" required />
          <label>Rôle<select name="role" defaultValue="viewer">{roles.map(([role, label]) => <option key={role} value={role}>{label}</option>)}</select></label>
        </ActionForm>
      </Card>
    </>
  );
}
