/**
 * Reels feed helpers (no React, so `node --test` can run them): which embed a link maps to and where
 * the stickers already given sit on the media. Spec 006 FR-06: nothing here fetches anything.
 */

export type Platform = "youtube" | "vimeo" | "instagram" | "tiktok" | "linkedin" | "other";

export type Media = {
  platform: Platform;
  /** Platform name shown on the poster and the fallback card. */
  label: string;
  host: string;
  /** The link, only when it is https. */
  openUrl: string | null;
  /** Iframe source, or null when the link cannot be embedded. */
  embed: string | null;
  /** Image the browser may load before the tap (YouTube only). */
  poster: string | null;
  /** Tall media (reels, shorts, TikTok) fill the card; wide media sit in a 16:9 frame. */
  tall: boolean;
};

const LABEL: Record<Platform, string> = {
  youtube: "YouTube",
  vimeo: "Vimeo",
  instagram: "Instagram",
  tiktok: "TikTok",
  linkedin: "LinkedIn",
  other: "Link",
};

export function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

export function parseMedia(url: string | null | undefined): Media | null {
  if (!url) return null;
  let u: URL;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (u.protocol !== "https:" && u.protocol !== "http:") return null;
  const secure = u.protocol === "https:";
  const h = u.hostname.replace(/^(www|m)\./, "");
  const base = { host: u.hostname.replace(/^www\./, ""), openUrl: secure ? u.href : null, embed: null, poster: null, tall: false };
  const make = (platform: Platform, extra: Partial<Media> = {}): Media => ({ ...base, platform, label: LABEL[platform], ...extra });
  if (!secure) return make("other");

  if (h === "youtu.be" || h === "youtube.com" || h === "youtube-nocookie.com") {
    const shorts = /^\/shorts\/([\w-]+)/.exec(u.pathname)?.[1];
    const id = h === "youtu.be" ? u.pathname.slice(1) : (u.searchParams.get("v") ?? shorts ?? /^\/embed\/([\w-]+)/.exec(u.pathname)?.[1] ?? null);
    if (id && /^[\w-]{6,20}$/.test(id))
      return make("youtube", {
        embed: `https://www.youtube-nocookie.com/embed/${id}?rel=0&playsinline=1`,
        poster: `https://i.ytimg.com/vi/${id}/hqdefault.jpg`,
        tall: Boolean(shorts),
      });
    return make("youtube");
  }
  if (h === "vimeo.com" || h === "player.vimeo.com") {
    const id = /^\/(?:video\/)?(\d+)/.exec(u.pathname)?.[1] ?? /^\/[\w-]+\/(\d+)/.exec(u.pathname)?.[1];
    return make("vimeo", id ? { embed: `https://player.vimeo.com/video/${id}` } : {});
  }
  if (h === "instagram.com" || h === "instagr.am") {
    const m = /\/(p|reel|reels|tv)\/([\w-]+)/.exec(u.pathname);
    if (m) return make("instagram", { embed: `https://www.instagram.com/${m[1] === "p" ? "p" : "reel"}/${m[2]}/embed`, tall: true });
    return make("instagram");
  }
  if (h === "tiktok.com") {
    const id = /\/video\/(\d{6,25})/.exec(u.pathname)?.[1];
    return make("tiktok", id ? { embed: `https://www.tiktok.com/embed/v2/${id}`, tall: true } : {});
  }
  if (h === "linkedin.com" || h.endsWith(".linkedin.com")) return make("linkedin");
  return make("other");
}

/** FNV-1a, 32 bit: tiny, stable across browsers and runs. */
export function hash(s: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return h >>> 0;
}

/**
 * Sticker slots as % of the media box: corners and edges only. The centre, the bottom strip (player
 * controls) and the top-centre (carousel dots) stay free.
 */
export const SLOTS: ReadonlyArray<readonly [number, number]> = [
  [11, 9],
  [89, 9],
  [7, 30],
  [93, 30],
  [7, 52],
  [93, 52],
  [10, 72],
  [90, 72],
];
export const MAX_STICKERS = 8;

export type Placed = { id: string; x: number; y: number; rot: number; mine: boolean; n: number };

/**
 * Where each given reaction sits on an item. One sticker per reaction id that has a count, then one
 * per extra count, at most `MAX_STICKERS`; `more` is what did not fit. Positions come from a hash of
 * (item key, reaction id) and walk over the whole catalogue, so they do not move when counts change.
 */
export function placeStickers(
  key: string,
  catalogue: string[],
  counts: Record<string, number>,
  mine: string[],
): { placed: Placed[]; more: number } {
  const used = new Set<number>();
  const slotOf = new Map<string, number>();
  for (const id of catalogue) {
    let s = hash(`${key}|${id}`) % SLOTS.length;
    for (let i = 0; i < SLOTS.length && used.has(s) && used.size < SLOTS.length; i++) s = (s + 1) % SLOTS.length;
    used.add(s);
    slotOf.set(id, s);
  }
  const at = (id: string, slot: number, i: number): Placed => {
    const [x, y] = SLOTS[slot];
    const j = i === 0 ? 0 : (hash(`${key}|${id}|${i}`) % 9) - 4;
    return { id, x: x + j, y: y + j, rot: (hash(`${key}|${id}|rot${i}`) % 37) - 18, mine: i === 0 && mine.includes(id), n: i };
  };
  const first: Placed[] = [];
  const extra: Placed[] = [];
  for (const id of catalogue) {
    const n = Math.max(0, counts[id] ?? 0);
    if (n > 0) first.push(at(id, slotOf.get(id) ?? 0, 0));
    for (let i = 1; i < n; i++) extra.push(at(id, hash(`${key}|${id}|${i}`) % SLOTS.length, i));
  }
  const all = [...first, ...extra];
  return { placed: all.slice(0, MAX_STICKERS), more: Math.max(0, all.length - MAX_STICKERS) };
}
