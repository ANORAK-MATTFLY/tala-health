import Link from "next/link";
import { redirect } from "next/navigation";
import { ActionForm } from "@/components/action-form.tsx";
import { Card } from "@/components/parts.tsx";
import { PasswordField } from "@/components/password-field.tsx";
import { answer, text, type Answer } from "@/lib/action.ts";
import { changePassword, findSession } from "@/lib/operators.ts";
import { sessionToken, setSession } from "@/lib/session.ts";

const signedIn = async () => (await findSession(await sessionToken())) ?? redirect("/login");

async function change(_: Answer, form: FormData) {
  "use server";
  const operator = await signedIn();
  return answer(async () => {
    await setSession(await changePassword(operator, text(form, "current"), text(form, "password")));
    redirect("/");
  });
}

export default async function Page() {
  const { mustChangePassword: first } = await signedIn();
  return (
    <main className="narrow">
      <h1>TALA Central</h1>
      <Card title={first ? "Choisissez votre mot de passe" : "Changer votre mot de passe"}
        note={first ? "Il remplace le mot de passe provisoire." : undefined}>
        <ActionForm action={change} submit="Enregistrer">
          {!first && <PasswordField label="Mot de passe actuel" name="current" autoComplete="current-password" />}
          <PasswordField label="Nouveau mot de passe" name="password" autoComplete="new-password"
            hint="12 caractères au moins. Par exemple, quatre mots à la suite." />
        </ActionForm>
        {!first && <p><Link href="/">Annuler</Link></p>}
      </Card>
    </main>
  );
}
