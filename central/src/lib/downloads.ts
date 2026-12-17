/**
 * Where hospitals download a new version: the private GitHub release, through links that GitHub makes and that stop working
 * within the hour. Nothing is copied here, and the installers are never public: they contain Mammo-CLIP.
 *
 * Needs GITHUB_TOKEN, which can only read that repository. Without it, hospitals need a USB stick.
 */
import * as z from "zod";
import { Refused, releases, type Hospital } from "./db.ts";
import { Unacceptable } from "./intake.ts";

const API = () => process.env.GITHUB_API ?? "https://api.github.com"; // another address: only for the tests
const repository = () => process.env.GITHUB_REPOSITORY ?? "ANORAK-MATTFLY/tala-health";

export const downloadsConfigured = () => Boolean(process.env.GITHUB_TOKEN);

const Manifest = z.object({
  version: z.string(),
  files: z.record(z.string(), z.object({ name: z.string(), size: z.number(), sha256: z.string() })),
});
export type Manifest = z.infer<typeof Manifest>;

/** What a signed file says. The signature is checked by the hospitals, which do not trust this server. */
export function readManifest(signed: string): Manifest | null {
  const [prefix, content, signature, ...more] = signed.split(".");
  if (prefix !== "TALAU1" || !content || !signature || more.length) return null;
  try {
    return Manifest.parse(JSON.parse(Buffer.from(content, "base64url").toString("utf8")));
  } catch {
    return null;
  }
}

interface Asset { id: number; name: string; size: number; digest: string | null }

const github = (path: string, accept: string) =>
  fetch(`${API()}/repos/${repository()}${path}`, {
    headers: { Authorization: `Bearer ${process.env.GITHUB_TOKEN}`, Accept: accept, "User-Agent": "tala-central" },
    redirect: "manual", cache: "no-store", signal: AbortSignal.timeout(15_000),
  });

async function assets(version: string): Promise<Asset[] | null> {
  const response = await github(`/releases/tags/v${version}`, "application/vnd.github+json");
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`GitHub answered ${response.status} for v${version}`);
  return (await response.json() as { assets: Asset[] }).assets;
}

/** Before hospitals hear of a version: GitHub must have the very files that were signed. */
export async function checkRelease({ version, files }: Manifest) {
  if (!downloadsConfigured()) return;
  let published: Asset[] | null;
  try {
    published = await assets(version);
  } catch (error) {
    console.error(error);
    throw new Refused("GitHub ne répond pas, ou refuse la clé GITHUB_TOKEN. Réessayez, puis vérifiez-la.");
  }
  if (!published) throw new Refused(`La version ${version} n'est pas publiée sur GitHub, ou la clé GITHUB_TOKEN n'y a pas accès.`);
  for (const file of Object.values(files)) {
    const asset = published.find((a) => a.name === file.name);
    if (!asset) throw new Refused(`GitHub n'a pas ${file.name} pour la version ${version}.`);
    if (asset.size !== file.size || (asset.digest && asset.digest !== `sha256:${file.sha256}`)) {
      throw new Refused(`${file.name} a changé sur GitHub depuis la signature : signez à nouveau la version ${version}.`);
    }
  }
}

const Query = z.object({ version: z.string().regex(/^\d+\.\d+\.\d+$/), system: z.enum(["windows", "macos", "server"]) });

/** A link for this hospital, for a version that was announced. It asks for another one to continue after a long cut. */
export async function downloadLink(hospital: Hospital, query: unknown): Promise<{ url: string }> {
  const wanted = Query.safeParse(query);
  if (!wanted.success) throw new Unacceptable(400, "Requête illisible.");
  const { version, system } = wanted.data;
  const file = readManifest((await (await releases()).findOne({ _id: version }))?.manifest ?? "")?.files[system];
  if (!file) throw new Unacceptable(404, "Cette version n'est pas proposée.");
  if (!downloadsConfigured()) throw new Unacceptable(404, "Cette mise à jour n'est pas sur internet : il faut la clé USB de l'équipe TALA.");
  const asset = (await assets(version))?.find((a) => a.name === file.name);
  const response = asset && await github(`/releases/assets/${asset.id}`, "application/octet-stream");
  const url = response?.headers.get("location");
  if (!url) throw new Error(`No link from GitHub for ${file.name} ${version}: ${response?.status ?? "missing"}`);
  console.log(`Download link: ${file.name} ${version} for ${hospital.name}`);
  return { url };
}
