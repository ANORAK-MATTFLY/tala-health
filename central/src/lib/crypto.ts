import { createCipheriv, createDecipheriv, createHash, randomBytes, randomInt, scrypt, timingSafeEqual } from "node:crypto";
import { promisify } from "node:util";
import { secretKey } from "./config.ts";

const LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"; // base32: no 0, 1 or 8, which look like letters

export const hash = (text: string) => createHash("sha256").update(text).digest("hex");

/** Cannot be guessed, so a plain hash of it is enough to store. */
export const newToken = () => randomBytes(32).toString("base64url");

/** For people to copy by hand. 16 characters are 80 bits. */
export const newCode = (length: number) => Array.from({ length }, () => LETTERS[randomInt(32)]).join("");

export const readable = (code: string) => code.match(/.{1,4}/g)!.join("-");

export const normalise = (code: string) => code.toUpperCase().replace(/[^A-Z0-9]/g, "");

// --- Passwords

const derive = promisify<string, Buffer, number, { N: number; r: number; p: number; maxmem: number }, Buffer>(scrypt);
const COST = { N: 2 ** 16, r: 8, p: 1, maxmem: 2 ** 27 };

export async function hashPassword(password: string): Promise<string> {
  const salt = randomBytes(16);
  return `${salt.toString("base64")}:${(await derive(password.normalize(), salt, 32, COST)).toString("base64")}`;
}

export async function isPassword(password: string, stored: string): Promise<boolean> {
  const [salt, expected] = stored.split(":").map((part) => Buffer.from(part, "base64"));
  return timingSafeEqual(await derive(password.normalize(), salt!, 32, COST), expected!);
}

// --- Encryption (AES-256-GCM): nonce, tag, content

export function encrypt(content: Buffer, purpose: Parameters<typeof secretKey>[0]): Buffer {
  const nonce = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", secretKey(purpose), nonce);
  const body = Buffer.concat([cipher.update(content), cipher.final()]);
  return Buffer.concat([nonce, cipher.getAuthTag(), body]);
}

export function decrypt(content: Buffer, purpose: Parameters<typeof secretKey>[0]): Buffer {
  const decipher = createDecipheriv("aes-256-gcm", secretKey(purpose), content.subarray(0, 12));
  decipher.setAuthTag(content.subarray(12, 28));
  return Buffer.concat([decipher.update(content.subarray(28)), decipher.final()]);
}
