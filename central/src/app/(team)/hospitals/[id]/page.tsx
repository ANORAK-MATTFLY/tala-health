import { revalidatePath } from "next/cache";
import { notFound } from "next/navigation";
import { ActionForm } from "@/components/action-form.tsx";
import { Badge, Card, Field, period, Periods, Table, Tile } from "@/components/parts.tsx";
import { WeeklyChart } from "@/components/weekly-chart.tsx";
import { answer, text, type Answer } from "@/lib/action.ts";
import { opinions, totals, weekly } from "@/lib/analytics.ts";
import { SLOW_SECONDS } from "@/lib/attention.ts";
import { computers, hospitals, images, installations, licences } from "@/lib/db.ts";
import { ago, date, dateTime, number, percent } from "@/lib/format.ts";
import { CODE_DAYS, createEnrolmentCode, revokeInstallation, setImagesAllowed } from "@/lib/hospitals.ts";
import { issueLicence, PLANS, today } from "@/lib/licence.ts";
import { operator } from "@/lib/session.ts";
import { withdraw } from "@/lib/training.ts";

export default async function Page({ params, searchParams }: PageProps<"/hospitals/[id]">) {
  const me = await operator();
  const { id } = await params;
  const days = period((await searchParams).jours);
  const hospital = await (await hospitals()).findOne({ _id: id });
  if (!hospital) notFound();
  const scope = { days, hospitalId: id };
  const [sum, weeks, opinion, connected, issued, sent, desks] = await Promise.all([
    totals(scope), weekly(scope), opinions(scope),
    (await installations()).find({ hospitalId: id, revoked: false }).sort({ createdAt: 1 }).toArray(),
    (await licences()).find({ hospitalId: id }).sort({ createdAt: -1 }).toArray(),
    (await images()).countDocuments({ hospitalId: id, state: { $ne: "rejected" } }),
    (await computers()).find({ hospitalId: id }).sort({ lastSeenAt: -1 }).toArray(),
  ]);
  const admin = me.role === "admin";

  async function connect() {
    "use server";
    const me = await operator("admin");
    return answer(async () => ({ done: `Valable ${CODE_DAYS} jours, pour une seule installation. Il ne sera plus affiché :`, secret: await createEnrolmentCode(id, me) }));
  }
  async function disconnect(_: Answer, form: FormData) {
    "use server";
    const me = await operator("admin");
    return answer(async () => { await revokeInstallation(text(form, "installation"), me); revalidatePath(`/hospitals/${id}`); });
  }
  async function license(_: Answer, form: FormData) {
    "use server";
    const me = await operator("admin");
    return answer(async () => { await issueLicence(id, text(form, "plan"), text(form, "expires"), me.name); revalidatePath(`/hospitals/${id}`); });
  }
  async function allowImages(_: Answer, form: FormData) {
    "use server";
    const me = await operator("admin");
    return answer(async () => {
      await setImagesAllowed(id, form.get("allowed") === "yes", text(form, "agreement"), me);
      revalidatePath(`/hospitals/${id}`);
    });
  }
  async function withdrawImages() {
    "use server";
    const me = await operator("admin");
    return answer(async () => {
      const name = (await (await hospitals()).findOne({ _id: id }))?.name ?? id;
      const count = await withdraw({ hospitalId: id }, me, name);
      revalidatePath(`/hospitals/${id}`);
      return { done: `${count} images supprimées.` };
    });
  }

  return (
    <>
      <h1>{hospital.name}</h1>
      <p className="note">{[hospital.city, hospital.contact, `créé le ${date(hospital.createdAt)}`].filter(Boolean).join(" · ")}</p>
      <Periods days={days} path={`/hospitals/${id}`} />
      <div className="tiles">
        <Tile label="Examens analysés" value={number(sum.exams)} />
        <Tile label="Seins signalés suspects" value={percent(sum.flagged, sum.breasts)} note={`${number(sum.flagged)} sur ${number(sum.breasts)}`} />
        <Tile label="Durée moyenne d'une analyse" value={sum.seconds === null ? "–" : `${number(Math.round(sum.seconds))} s`} />
        <Tile label="Médecins d'accord" value={percent(opinion.agrees, opinion.given)} note={`${number(opinion.given)} avis`} />
      </div>
      <Card title="Examens par semaine"><WeeklyChart weeks={weeks} /></Card>

      <Card title="Postes" note="Chaque ordinateur qui analyse, seul ou relié au serveur de l'hôpital. Un identifiant au hasard : aucun nom.">
        <Table head={["Poste", "Version", "Système", "Mémoire", "Analyse habituelle", "Dernier contact"]} empty="Aucun poste ne s'est encore signalé."
          rows={desks.map((c) => ({
            key: c._id,
            cells: [c._id.split(":")[1]!.slice(0, 8).toUpperCase(), c.version, c.system, c.memoryGb === null ? "–" : `${c.memoryGb} Go`,
              c.seconds === null ? "–" : c.seconds > SLOW_SECONDS ? <Badge key="s" kind="bad">{`${Math.round(c.seconds)} s`}</Badge> : `${Math.round(c.seconds)} s`,
              ago(c.lastSeenAt)],
          }))} />
      </Card>

      <Card title="Installations" note="Le serveur de l'hôpital, ou un ordinateur utilisé seul. Les postes reliés à un serveur passent par lui.">
        <Table head={["Type", "Version", "Dernier contact", "Comptes", "En attente", "Sauvegarde", ""]} empty="Aucune installation connectée."
          rows={connected.map((i) => ({
            key: i._id,
            cells: [i.kind === "server" ? "Serveur" : "Ordinateur seul", i.version, ago(i.lastSeenAt), i.status.accounts ?? "–", i.status.pending ?? "–",
              i.status.backup_problem ? <Badge key="s" kind="bad">Échec</Badge> : i.status.last_backup ? dateTime(i.status.last_backup) : "–",
              admin && (
                <ActionForm key="a" action={disconnect} submit="Déconnecter" kind="danger" inline
                  confirm="Cette installation ne pourra plus rien envoyer ni recevoir. L'hôpital continue de travailler. Continuer ?">
                  <input type="hidden" name="installation" value={i._id} />
                </ActionForm>
              )],
          }))} />
        {admin && (
          <>
            <h3>Connecter une installation</h3>
            <p className="note">Un administrateur de l'hôpital tape ce code dans TALA Health : son nom, en haut à gauche, puis TALA Central.</p>
            <ActionForm action={connect} submit="Créer un code" kind="quiet" />
          </>
        )}
      </Card>

      <div className="columns-2">
        <Card title="Licence" note="Une licence expirée affiche un avertissement à l'hôpital, sans bloquer les analyses.">
          <Table head={["Formule", "Fin", "Créée par", ""]} empty="Aucune licence." rows={issued.map((l, i) => ({
            key: l._id,
            cells: [l.plan, date(l.expires), l.createdBy,
              i > 0 ? <Badge key="b" kind="plain">Remplacée</Badge> : l.expires < today() ? <Badge key="b" kind="bad">Expirée</Badge>
                : <a key="f" href={`/licences/${l._id}`}>Fichier</a>],
          }))} />
          {admin && (
            <>
              <h3>Nouvelle licence</h3>
              <p className="note">L'hôpital la reçoit à son prochain contact. Sans internet, apportez le fichier sur une clé USB.</p>
              <ActionForm action={license} submit="Créer la licence">
                <label>Formule<select name="plan">{PLANS.map((p) => <option key={p}>{p}</option>)}</select></label>
                <Field label="Dernier jour" name="expires" type="date" min={today()} required />
              </ActionForm>
            </>
          )}
        </Card>

        <Card title="Images pour l'entraînement" note="Anonymisées à l'hôpital avant l'envoi. Il faut aussi l'accord de son administrateur, puis celui du médecin pour chaque examen.">
          <p>
            {hospital.imagesAllowed ? <Badge kind="ok">Autorisé</Badge> : <Badge kind="plain">Arrêté</Badge>} {number(sent)} images reçues
            {hospital.agreement && <><br /><span className="note">Accord : {hospital.agreement}</span></>}
          </p>
          {admin && (
            <>
              <ActionForm action={allowImages} submit={hospital.imagesAllowed ? "Arrêter l'envoi" : "Autoriser l'envoi"} kind={hospital.imagesAllowed ? "danger" : "primary"}>
                <input type="hidden" name="allowed" value={hospital.imagesAllowed ? "no" : "yes"} />
                {!hospital.imagesAllowed && <Field label="Référence de l'accord signé avec l'hôpital" name="agreement" required maxLength={300} defaultValue={hospital.agreement} />}
              </ActionForm>
              {sent > 0 && (
                <>
                  <h3>Retirer les images</h3>
                  <ActionForm action={withdrawImages} submit="Supprimer toutes les images" kind="danger"
                    confirm={`Supprimer définitivement les ${sent} images de cet hôpital ?`} />
                </>
              )}
            </>
          )}
        </Card>
      </div>
    </>
  );
}
