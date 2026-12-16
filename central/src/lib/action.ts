/** What a form's action answers: a problem, or something to show (a code, a password) once it is done. */
import { unstable_rethrow } from "next/navigation";
import { Refused } from "./db.ts";

export interface Answer { problem?: string; done?: string; secret?: string }

export async function answer(work: () => Promise<Answer | void>): Promise<Answer> {
  try {
    return (await work()) ?? { done: "C'est fait." };
  } catch (error) {
    unstable_rethrow(error); // redirections
    if (error instanceof Refused) return { problem: error.message };
    console.error(error);
    return { problem: "Erreur du serveur. Réessayez." };
  }
}

export const text = (form: FormData, name: string) => {
  const value = form.get(name);
  return typeof value === "string" ? value : "";
};
