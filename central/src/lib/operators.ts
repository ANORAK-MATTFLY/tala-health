/** The team's accounts and logins: a long password, then the 6 digits of an authenticator app, always. */
import { randomUUID } from "node:crypto";
import { decrypt, encrypt, hash, hashPassword, isPassword, newCode, newToken, totpStep } from "./crypto.ts";
import { writeTo, writeToAdmins } from "./mail.ts";
import { operators, record, Refused, sessions, type Operator, type OperatorRole } from "./db.ts";

export const ROLES: Record<OperatorRole, string> = {
  admin: "Administrateur",
  reviewer: "Relecteur d'images",
  viewer: "Lecteur",
};
export const SESSION_HOURS = 12;
const ATTEMPTS = 5;
const LOCK_MINUTES = 15;
const WRONG = "Adresse ou mot de passe incorrect.";

export async function createOperator(email: string, name: string, role: OperatorRole, by: string): Promise<string> {
  const address = email.trim().toLowerCase();
  if (!/^\S+@\S+\.\S+$/.test(address)) throw new Refused("Cette adresse e-mail n'est pas valide.");
  if (!name.trim()) throw new Refused("Indiquez le nom de la personne.");
  if (!(role in ROLES)) throw new Refused("Ce rôle n'existe pas.");
  const password = newCode(16);
  try {
    await (await operators()).insertOne({
      _id: randomUUID(), email: address, name: name.trim(), role, active: true, password: await hashPassword(password),
      mustChangePassword: true, secondFactor: null, secondFactorConfirmed: false, lastStep: 0, failures: 0,
      lockedUntil: null, createdAt: new Date(),
    });
  } catch (error) {
    if ((error as { code?: number }).code === 11000) throw new Refused("Un compte a déjà cette adresse.");
    throw error;
  }
  await record(by, "Compte créé", `${name.trim()} (${ROLES[role]})`);
  await writeToAdmins("compte créé", `${by} a créé un compte pour ${name.trim()} (${address}), ${ROLES[role]}.`, "/team");
  await writeTo([address], "votre compte", `Bonjour ${name.trim()},\n\nUn compte a été créé pour vous. ${by} vous donnera votre mot de `
    + "passe provisoire. À la première connexion, il faudra une application d'authentification sur votre téléphone.");
  return password;
}

/** Counts a wrong answer; after too many, nobody can try for a while. */
async function fail(operator: Operator, message: string): Promise<never> {
  const { failures } = (await (await operators()).findOneAndUpdate(
    { _id: operator._id }, { $inc: { failures: 1 } }, { returnDocument: "after" }))!;
  if (failures >= ATTEMPTS) {
    await (await operators()).updateOne({ _id: operator._id },
      { $set: { failures: 0, lockedUntil: new Date(Date.now() + LOCK_MINUTES * 60_000) } });
    await record(operator.name, `Compte bloqué ${LOCK_MINUTES} minutes`, "trop d'essais");
    await writeToAdmins("compte bloqué", `Trop d'essais de connexion au compte de ${operator.name} (${operator.email}) : il est bloqué `
      + `${LOCK_MINUTES} minutes. Si ce n'est pas cette personne, quelqu'un essaie peut-être d'entrer.`, "/audit");
  }
  throw new Refused(message);
}

function refuseLocked(operator: Operator) {
  if (operator.lockedUntil && operator.lockedUntil > new Date()) {
    throw new Refused(`Trop d'essais : ce compte est bloqué ${LOCK_MINUTES} minutes.`);
  }
}

const NOBODY = hashPassword("nobody");

/** The first step. The session it opens gives access to nothing but the second one. */
export async function signIn(email: string, password: string): Promise<string> {
  const operator = await (await operators()).findOne({ email: email.trim().toLowerCase() });
  if (!operator) {
    await isPassword(password, await NOBODY); // as slow as for a real account
    throw new Refused(WRONG);
  }
  refuseLocked(operator);
  if (!(await isPassword(password, operator.password)) || !operator.active) return fail(operator, WRONG);
  return openSession(operator, false);
}

async function openSession(operator: Operator, complete: boolean): Promise<string> {
  const token = newToken();
  const minutes = complete ? SESSION_HOURS * 60 : 10;
  await (await sessions()).insertOne({
    _id: hash(token), operatorId: operator._id, complete, expiresAt: new Date(Date.now() + minutes * 60_000),
  });
  return token;
}

export async function findSession(token: string | undefined): Promise<{ operator: Operator; complete: boolean } | null> {
  if (!token) return null;
  const session = await (await sessions()).findOne({ _id: hash(token), expiresAt: { $gt: new Date() } });
  const operator = session && (await (await operators()).findOne({ _id: session.operatorId, active: true }));
  return operator ? { operator, complete: session.complete } : null;
}

/** The secret to add to the authenticator app; null once that is done: it is never shown again. */
export async function secondFactorToSetUp(operator: Operator): Promise<string | null> {
  if (operator.secondFactorConfirmed) return null;
  if (operator.secondFactor) return decrypt(Buffer.from(operator.secondFactor, "base64"), "second-factor").toString();
  const secret = newCode(32);
  await (await operators()).updateOne({ _id: operator._id },
    { $set: { secondFactor: encrypt(Buffer.from(secret), "second-factor").toString("base64") } });
  return secret;
}

/** The second step: a new, complete session replaces the first one. */
export async function confirmSecondFactor(token: string, digits: string): Promise<string> {
  const found = await findSession(token);
  if (!found?.operator.secondFactor) throw new Refused("Recommencez la connexion.");
  const { operator } = found;
  refuseLocked(operator);
  const secret = decrypt(Buffer.from(operator.secondFactor!, "base64"), "second-factor").toString();
  const step = totpStep(secret, digits.replace(/\s/g, ""));
  if (step === null) return fail(operator, "Ce code est incorrect ou n'est plus valable. Attendez le suivant.");
  const used = await (await operators()).updateOne({ _id: operator._id, lastStep: { $lt: step } },
    { $set: { lastStep: step, secondFactorConfirmed: true, failures: 0, lockedUntil: null } });
  if (!used.modifiedCount) throw new Refused("Ce code a déjà servi. Attendez le suivant.");
  await signOut(token);
  await record(operator.name, "Connexion");
  return openSession(operator, true);
}

export async function signOut(token: string) {
  await (await sessions()).deleteOne({ _id: hash(token) });
}

/** `current` is not asked at the first login: the person has just typed the temporary password. */
export async function changePassword(operator: Operator, current: string | null, password: string): Promise<string> {
  if (!operator.mustChangePassword) {
    refuseLocked(operator);
    if (!(await isPassword(current ?? "", operator.password))) return fail(operator, "Le mot de passe actuel est incorrect.");
  }
  if (password.length < 12) {
    throw new Refused(`Ce mot de passe est trop court : ${password.length} caractères au lieu de 12 au moins.`);
  }
  if (await isPassword(password, operator.password)) throw new Refused("C'est déjà votre mot de passe actuel. Choisissez-en un autre.");
  await (await operators()).updateOne({ _id: operator._id },
    { $set: { password: await hashPassword(password), mustChangePassword: false, failures: 0 } });
  await (await sessions()).deleteMany({ operatorId: operator._id });
  await record(operator.name, "Mot de passe changé");
  return openSession(operator, true);
}

/** For someone who lost their password or phone: a temporary password, and the second factor to set up again. */
export async function resetAccess(id: string, by: string): Promise<string> {
  const password = newCode(16);
  const operator = await (await operators()).findOneAndUpdate({ _id: id }, {
    $set: { password: await hashPassword(password), mustChangePassword: true, secondFactor: null,
      secondFactorConfirmed: false, failures: 0, lockedUntil: null },
  });
  if (!operator) throw new Refused("Ce compte n'existe pas.");
  await (await sessions()).deleteMany({ operatorId: id });
  await record(by, "Accès réinitialisé", operator.name);
  await writeToAdmins("accès réinitialisé", `${by} a réinitialisé l'accès de ${operator.name} (${operator.email}).`, "/team");
  return password;
}

export async function updateOperator(id: string, change: { role?: OperatorRole; active?: boolean }, by: Operator) {
  if (id === by._id) throw new Refused("Un autre administrateur doit modifier votre propre compte.");
  if (change.role && !(change.role in ROLES)) throw new Refused("Ce rôle n'existe pas.");
  const operator = await (await operators()).findOneAndUpdate({ _id: id }, { $set: change }, { returnDocument: "after" });
  if (!operator) throw new Refused("Ce compte n'existe pas.");
  if (!operator.active) await (await sessions()).deleteMany({ operatorId: id });
  const action = change.active === undefined ? "Rôle changé" : operator.active ? "Compte rouvert" : "Compte fermé";
  await record(by.name, action, `${operator.name} (${ROLES[operator.role]})`);
  await writeToAdmins(action.toLowerCase(), `${action} par ${by.name} : ${operator.name} (${operator.email}), ${ROLES[operator.role]}.`, "/team");
}
