import Link from "next/link";
import { redirect } from "next/navigation";
import type { ReactNode } from "react";
import { Mark } from "@/components/mark.tsx";
import { Nav } from "@/components/nav.tsx";
import { record } from "@/lib/db.ts";
import { ROLES, signOut } from "@/lib/operators.ts";
import { clearSession, operator, sessionToken } from "@/lib/session.ts";

async function leave() {
  "use server";
  const { name } = await operator();
  await signOut((await sessionToken())!);
  await clearSession();
  await record(name, "Déconnexion");
  redirect("/login");
}

export default async function Layout({ children }: { children: ReactNode }) {
  const me = await operator();
  const items: [string, string][] = [["/", "Vue d'ensemble"], ["/hospitals", "Hôpitaux"], ["/analytics", "Analyses"], ["/studies", "Études"], ["/help", "Demandes d'aide"]];
  if (me.role !== "viewer") items.push(["/images", "Images"]);
  if (me.role === "admin") items.push(["/releases", "Versions"], ["/team", "Équipe"], ["/audit", "Journal"]);
  return (
    <>
      <header>
        <strong className="brand"><Mark />TALA Central</strong>
        <Nav items={items} />
        <form action={leave}>
          <span>{me.name}, {ROLES[me.role]}</span>
          <Link href="/login/password">Mot de passe</Link>
          <button className="quiet">Se déconnecter</button>
        </form>
      </header>
      <main>{children}</main>
    </>
  );
}
