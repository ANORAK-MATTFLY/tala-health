import { redirect } from "next/navigation";
import { ActionForm } from "@/components/action-form.tsx";
import { Card, Field } from "@/components/parts.tsx";
import { answer, text, type Answer } from "@/lib/action.ts";
import { Refused } from "@/lib/db.ts";
import { changePassword, findSession } from "@/lib/operators.ts";
import { sessionToken, setSession } from "@/lib/session.ts";

const complete = async () => {
  const session = await findSession(await sessionToken());
  if (!session?.complete) redirect("/login");
  return session.operator;
};

async function change(_: Answer, form: FormData) {
  "use server";
  const operator = await complete();
  return answer(async () => {
    if (text(form, "password") !== text(form, "again")) throw new Refused("Les deux mots de passe sont différents.");
    await setSession(await changePassword(operator, text(form, "current"), text(form, "password")));
    redirect("/");
  });
}

export default async function Page() {
  const { mustChangePassword: first } = await complete();
  return (
    <main className="narrow">
      <h1>TALA Central</h1>
      <Card title="Choisir votre mot de passe" note="Au moins 12 caractères. Plusieurs mots à la suite sont plus faciles à retenir.">
        <ActionForm action={change} submit="Enregistrer">
          {/* A browser may hold another password for this site, and would fill it in here. */}
          <Field label={first ? "Mot de passe provisoire (celui qui vous a été donné)" : "Mot de passe actuel"} name="current" type="password"
            autoComplete={first ? "off" : "current-password"} required />
          <Field label="Nouveau mot de passe" name="password" type="password" autoComplete="new-password" required minLength={12} />
          <Field label="Le même, encore une fois" name="again" type="password" autoComplete="new-password" required />
        </ActionForm>
      </Card>
    </main>
  );
}
