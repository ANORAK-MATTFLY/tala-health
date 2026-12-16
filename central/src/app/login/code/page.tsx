import { redirect } from "next/navigation";
import { toDataURL } from "qrcode";
import { ActionForm } from "@/components/action-form.tsx";
import { Card, Field } from "@/components/parts.tsx";
import { answer, text, type Answer } from "@/lib/action.ts";
import { readable } from "@/lib/crypto.ts";
import { confirmSecondFactor, findSession, secondFactorToSetUp } from "@/lib/operators.ts";
import { sessionToken, setSession } from "@/lib/session.ts";

async function confirm(_: Answer, form: FormData) {
  "use server";
  return answer(async () => {
    await setSession(await confirmSecondFactor((await sessionToken()) ?? "", text(form, "digits")));
    redirect("/");
  });
}

export default async function Page() {
  const session = await findSession(await sessionToken());
  if (!session) redirect("/login");
  if (session.complete) redirect("/");
  const secret = await secondFactorToSetUp(session.operator);
  const link = `otpauth://totp/TALA%20Central:${encodeURIComponent(session.operator.email)}?secret=${secret}&issuer=TALA%20Central`;
  return (
    <main className="narrow">
      <h1>TALA Central</h1>
      <Card title={secret ? "Protéger votre compte" : "Code de l'application"}>
        {secret && (
          <>
            <p className="note">Ajoutez ce compte dans une application d'authentification (Google Authenticator, Aegis…), en scannant
              l'image ou en tapant la clé. Elles ne seront plus affichées ensuite.</p>
            <img src={await toDataURL(link, { margin: 2, width: 220 })} width={220} height={220} alt="Code à scanner" />
            <p><code>{readable(secret)}</code></p>
          </>
        )}
        <ActionForm action={confirm} submit="Se connecter">
          <Field label="Les 6 chiffres affichés par l'application" name="digits" inputMode="numeric" autoComplete="one-time-code" required autoFocus />
        </ActionForm>
      </Card>
    </main>
  );
}
