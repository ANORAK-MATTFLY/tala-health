import { body, respond } from "@/lib/http.ts";
import { authenticate, MAX_IMAGE_BYTES, receiveImage } from "@/lib/intake.ts";

export const PUT = (request: Request, { params }: { params: Promise<{ id: string }> }) =>
  respond(async () => {
    const { hospital } = await authenticate(request.headers.get("authorization"));
    const query = Object.fromEntries(new URL(request.url).searchParams);
    await receiveImage(hospital, (await params).id, query, await body(request, MAX_IMAGE_BYTES));
  });
