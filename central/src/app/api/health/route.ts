import { database } from "@/lib/db.ts";
import { respond } from "@/lib/http.ts";

export const dynamic = "force-dynamic";

export const GET = () =>
  respond(async () => {
    await (await database()).command({ ping: 1 });
    return { status: "ok", server: "central" };
  });
