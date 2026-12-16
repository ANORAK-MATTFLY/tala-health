import { json, respond } from "@/lib/http.ts";
import { enrol } from "@/lib/intake.ts";

export const POST = (request: Request) => respond(async () => enrol(await json(request)));
