/** Accept only what our own software makes: a grayscale PNG with no text, date or other field that could name someone. */
const SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
const PIXELS_ONLY = new Set(["IHDR", "IDAT", "IEND"]);

export function isPlainPng(content: Buffer): boolean {
  if (!content.subarray(0, 8).equals(SIGNATURE)) return false;
  let at = 8;
  let first = true;
  while (at + 12 <= content.length) {
    const size = content.readUInt32BE(at);
    const type = content.toString("latin1", at + 4, at + 8);
    if (!PIXELS_ONLY.has(type) || (type === "IHDR") !== first) return false;
    if (first) {
      const [width, height] = [content.readUInt32BE(at + 8), content.readUInt32BE(at + 12)];
      if (size !== 13 || !width || !height || width > 8000 || height > 8000 || content[at + 17] !== 0) return false;
    }
    first = false;
    at += 12 + size;
    if (type === "IEND") return at === content.length; // nothing hidden after the end
  }
  return false;
}
