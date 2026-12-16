/** Who is asking for this page, or pressing this button. Every page and every action starts with `operator()`. */
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import type { Operator, OperatorRole } from "./db.ts";
import { findSession, SESSION_HOURS } from "./operators.ts";

const NAME = "tala_session";

export const sessionToken = async () => (await cookies()).get(NAME)?.value;

export async function setSession(token: string) {
  (await cookies()).set(NAME, token, {
    httpOnly: true, secure: process.env.NODE_ENV === "production", sameSite: "lax", path: "/", maxAge: SESSION_HOURS * 3600,
  });
}

export async function clearSession() {
  (await cookies()).delete(NAME);
}

/** Sends to the missing step of the login, or away from what this role may not see. */
export async function operator(...roles: OperatorRole[]): Promise<Operator> {
  const session = await findSession(await sessionToken());
  if (!session) redirect("/login");
  if (!session.complete) redirect("/login/code");
  if (session.operator.mustChangePassword) redirect("/login/password");
  if (roles.length && !roles.includes(session.operator.role)) redirect("/");
  return session.operator;
}
