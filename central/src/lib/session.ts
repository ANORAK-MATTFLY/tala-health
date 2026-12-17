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

/** Sends to the login, to the choice of a password, or away from what this role may not see. */
export async function operator(...roles: OperatorRole[]): Promise<Operator> {
  const operator = await findSession(await sessionToken());
  if (!operator) redirect("/login");
  if (operator.mustChangePassword) redirect("/login/password");
  if (roles.length && !roles.includes(operator.role)) redirect("/");
  return operator;
}
