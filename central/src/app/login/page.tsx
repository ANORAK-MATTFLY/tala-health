import { redirect } from "next/navigation";
import { ActionForm } from "@/components/action-form.tsx";
import { Mark } from "@/components/mark.tsx";
import { Card, Field } from "@/components/parts.tsx";
import { PasswordField } from "@/components/password-field.tsx";
import { answer, text, type Answer } from "@/lib/action.ts";
import { signIn } from "@/lib/operators.ts";
import { setSession } from "@/lib/session.ts";

async function enter(_: Answer, form: FormData) {
  "use server";
  return answer(async () => {
    await setSession(await signIn(text(form, "email"), text(form, "password")));
    redirect("/"); // or to the choice of a password, the first time
  });
}

export default function Page() {
  return (
    <main className="narrow">
      <h1 className="brand"><Mark size={40} />TALA Central</h1>
      <Card title="Connexion">
        <ActionForm action={enter} submit="Se connecter">
          <Field label="Adresse e-mail" name="email" type="email" autoComplete="username" required autoFocus />
          <PasswordField label="Mot de passe" name="password" autoComplete="current-password" />
        </ActionForm>
      </Card>
    </main>
  );
}
