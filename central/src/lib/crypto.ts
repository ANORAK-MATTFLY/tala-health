import { createCipheriv, createDecipheriv, createHash, createHmac, randomBytes, randomInt, scrypt, timingSafeEqual } from "node:crypto";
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

// --- Second factor (TOTP, RFC 6238): the 6 digits of an authenticator app

const STEP_SECONDS = 30;

export function totp(secret: string, step: number): string {
  let bits = "";
  for (const letter of secret) bits += LETTERS.indexOf(letter).toString(2).padStart(5, "0");
  const key = Buffer.from(bits.match(/.{8}/g)!.map((byte) => parseInt(byte, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(step));
  const digest = createHmac("sha1", key).update(counter).digest();
  const offset = digest.at(-1)! & 0xf;
  return String((digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

/** The step the digits belong to, 30 seconds early or late included; null when they are wrong. */
export function totpStep(secret: string, digits: string, now = Date.now()): number | null {
  const current = Math.floor(now / 1000 / STEP_SECONDS);
  const given = Buffer.from(digits.padEnd(6).slice(0, 6));
  for (const step of [current, current - 1, current + 1]) {
    if (given.length === 6 && timingSafeEqual(Buffer.from(totp(secret, step)), given)) return step;
  }
  return null;
}
