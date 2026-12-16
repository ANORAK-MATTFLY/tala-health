import { json, respond } from "@/lib/http.ts";
import { authenticate, sync } from "@/lib/intake.ts";

export const POST = (request: Request) =>
  respond(async () => sync(await authenticate(request.headers.get("authorization")), await json(request)));
