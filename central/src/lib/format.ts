export const number = (n: number) => n.toLocaleString("fr-FR");
export const percent = (part: number, whole: number) => (whole ? `${Math.round((100 * part) / whole)} %` : "–");
export const date = (d: Date | string) => new Date(d).toLocaleDateString("fr-FR", { timeZone: "Africa/Kinshasa" });
export const dateTime = (d: Date | string) =>
  new Date(d).toLocaleString("fr-FR", { timeZone: "Africa/Kinshasa", dateStyle: "short", timeStyle: "short" });

export function ago(d: Date): string {
  const minutes = Math.round((Date.now() - d.getTime()) / 60_000);
  if (minutes < 2) return "à l'instant";
  if (minutes < 120) return `il y a ${minutes} minutes`;
  if (minutes < 2 * 1440) return `il y a ${Math.round(minutes / 60)} heures`;
  return `il y a ${Math.round(minutes / 1440)} jours`;
}
