import { Unacceptable } from "./intake.ts";

/** For the hospitals' API: our refusals as JSON, anything else as a 500 without details. */
export async function respond(work: () => Promise<unknown>): Promise<Response> {
  try {
    return Response.json((await work()) ?? { status: "ok" });
  } catch (error) {
    if (error instanceof Unacceptable) return Response.json({ message: error.message }, { status: error.status });
    console.error(error);
    return Response.json({ message: "Erreur du serveur." }, { status: 500 });
  }
}

/** The body, refused as soon as it is too large. */
export async function body(request: Request, limit: number): Promise<Buffer> {
  const parts: Uint8Array[] = [];
  let size = 0;
  for await (const part of request.body ?? []) {
    size += part.length;
    if (size > limit) throw new Unacceptable(413, "Envoi trop volumineux.");
    parts.push(part);
  }
  return Buffer.concat(parts);
}

export async function json(request: Request): Promise<unknown> {
  const content = await body(request, 1024 * 1024);
  try {
    return JSON.parse(content.toString("utf8"));
  } catch {
    throw new Unacceptable(400, "Requête illisible.");
  }
}
