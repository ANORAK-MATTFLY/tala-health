/** The database: what each collection holds, and its indexes. No patient's name, number or date of birth anywhere. */
import { GridFSBucket, MongoClient, type Collection, type Db } from "mongodb";
import { databaseUrl } from "./config.ts";

export type OperatorRole = "admin" | "reviewer" | "viewer";

/** Someone of the TALA team. Doctors' accounts stay in their hospital. */
export interface Operator {
  _id: string;
  email: string;
  name: string;
  role: OperatorRole;
  active: boolean;
  password: string;
  mustChangePassword: boolean;
  failures: number;
  lockedUntil: Date | null;
  createdAt: Date;
}

export interface OperatorSession {
  _id: string; // hash of the cookie
  operatorId: string;
  expiresAt: Date;
}

export interface Hospital {
  _id: string;
  name: string;
  city: string;
  contact: string;
  imagesAllowed: boolean;
  agreement: string; // reference of the signed agreement about images
  createdAt: Date;
}

/** A hospital server, or a computer used alone: what talks to us. */
export interface Installation {
  _id: string;
  hospitalId: string;
  keyHash: string;
  kind: "server" | "computer";
  version: string;
  status: InstallationStatus;
  createdAt: Date;
  lastSeenAt: Date;
  revoked: boolean;
}

export interface InstallationStatus {
  system?: string;
  accounts?: number;
  pending?: number; // items waiting to be sent
  last_backup?: string | null;
  backup_problem?: string;
}

/** A code that connects one installation, once. */
export interface Enrolment {
  _id: string; // its hash
  hospitalId: string;
  expiresAt: Date;
}

export interface Licence {
  _id: string;
  hospitalId: string;
  plan: string;
  expires: string; // YYYY-MM-DD, included
  file: string; // signed: see licence.ts
  createdAt: Date;
  createdBy: string;
}

export type Side = "L" | "R";
export type Conclusion = "cancer" | "no_cancer" | "unknown";

export interface Feedback {
  agrees: boolean;
  conclusion: Conclusion;
  basis: "biopsy" | "radiologist" | "none";
}

export interface Breast {
  side: Side | "";
  views: number;
  score: number;
  flagged: boolean;
  outcome: string;
}

/** The figures of one exam. The feedback may arrive first: the other fields are then missing for a while. */
export interface Exam {
  _id: string; // hospital:exam, so that a hospital cannot touch another's
  hospitalId: string;
  installationId?: string;
  day?: Date; // without the time, which could help to recognise someone
  model?: string;
  threshold?: number;
  version?: string;
  seconds?: number;
  images?: number;
  breasts?: Breast[];
  feedback?: Partial<Record<Side, Feedback>>;
}

/** An exam that its hospital deleted for good: only its reference, so that nothing of it is ever taken back. */
export interface DeletedExam {
  _id: string; // hospital:exam
  hospitalId: string;
  exam: string;
  at: Date;
}

export interface TrainingImage {
  _id: string; // hospital:image
  hospitalId: string;
  examId: string; // Exam._id
  side: Side;
  view: "CC" | "MLO";
  size: number;
  file: string; // name in GridFS, encrypted
  state: "pending" | "approved" | "rejected";
  reviewedBy: string | null;
  receivedAt: Date;
}

export interface Release {
  _id: string; // version of the app, or "model-" and that of a model: they are numbered separately
  kind?: "model"; // missing for the app
  notes: string;
  manifest?: string; // signed by packaging/sign_release.py; without it, hospitals only learn that the version exists
  createdAt: Date;
}

export interface Mail {
  to: string;
  subject: string;
  text: string;
  createdAt: Date; // deleted after 30 days
  nextTry: Date;
  sentAt: Date | null;
  problem: string;
}

/** A concern the administrators were told about, for as long as it lasts. */
export interface Alert {
  _id: string; // Concern.key
  since: Date;
}

export interface AuditLine {
  at: Date;
  who: string;
  action: string;
  about: string;
}

let connection: Promise<{ client: MongoClient; db: Db }> | undefined;

async function connect() {
  const client = await new MongoClient(databaseUrl(), { serverSelectionTimeoutMS: 5000 }).connect();
  const db = client.db();
  await Promise.all([
    db.collection("operators").createIndex({ email: 1 }, { unique: true }),
    db.collection("sessions").createIndex({ expiresAt: 1 }, { expireAfterSeconds: 0 }),
    db.collection("enrolments").createIndex({ expiresAt: 1 }, { expireAfterSeconds: 0 }),
    db.collection("installations").createIndex({ keyHash: 1 }, { unique: true }),
    db.collection("installations").createIndex({ hospitalId: 1 }),
    db.collection("licences").createIndex({ hospitalId: 1, createdAt: -1 }),
    db.collection("exams").createIndex({ day: 1, hospitalId: 1 }),
    db.collection("images").createIndex({ state: 1, receivedAt: 1 }),
    db.collection("images").createIndex({ hospitalId: 1 }),
    db.collection("images").createIndex({ examId: 1 }),
    db.collection("deletedExams").createIndex({ hospitalId: 1, at: -1 }),
    db.collection("audit").createIndex({ at: -1 }),
    db.collection("mails").createIndex({ createdAt: 1 }, { expireAfterSeconds: 30 * 86_400 }),
    db.collection("mails").createIndex({ sentAt: 1, nextTry: 1 }),
  ]);
  return { client, db };
}

/** One connection for the process; tried again if it failed. */
export async function database(): Promise<Db> {
  connection ??= connect().catch((error) => {
    connection = undefined;
    throw error;
  });
  return (await connection).db;
}

export async function disconnect() {
  await (await connection)?.client.close();
  connection = undefined;
}

const collection = <T extends object>(name: string) => async (): Promise<Collection<T>> => (await database()).collection<T>(name);

export const operators = collection<Operator>("operators");
export const sessions = collection<OperatorSession>("sessions");
export const hospitals = collection<Hospital>("hospitals");
export const installations = collection<Installation>("installations");
export const enrolments = collection<Enrolment>("enrolments");
export const licences = collection<Licence>("licences");
export const exams = collection<Exam>("exams");
export const images = collection<TrainingImage>("images");
export const deletedExams = collection<DeletedExam>("deletedExams");
export const releases = collection<Release>("releases");
export const mails = collection<Mail>("mails");
export const alerts = collection<Alert>("alerts");
export const audit = collection<AuditLine>("audit");
export const imageFiles = async () => new GridFSBucket(await database(), { bucketName: "imageFiles" });

export async function record(who: string, action: string, about = "") {
  await (await audit()).insertOne({ at: new Date(), who, action, about });
}

/** An error whose message, in French, is for the person in front of the screen. */
export class Refused extends Error {}
