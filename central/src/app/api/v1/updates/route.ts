import { downloadLink } from "@/lib/downloads.ts";
import { respond } from "@/lib/http.ts";
import { authenticate } from "@/lib/intake.ts";

export const GET = (request: Request) =>
  respond(async () => {
    const { hospital } = await authenticate(request.headers.get("authorization"));
    return downloadLink(hospital, Object.fromEntries(new URL(request.url).searchParams));
  });
