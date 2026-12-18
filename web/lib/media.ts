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

/** Spanish "hace 2 h" for a past instant; `now` is passed in so the caller owns the clock. */
export function timeAgo(iso: string, now: number): string {
  const ms = now - new Date(iso).getTime();
  const min = Math.floor(ms / 60_000);
  if (!Number.isFinite(min) || min < 1) return "recién";
  if (min < 60) return `hace ${min} min`;
  const h = Math.floor(min / 60);
  if (h < 24) return `hace ${h} h`;
  const d = Math.floor(h / 24);
  if (d < 7) return `hace ${d} d`;
  const w = Math.floor(d / 7);
  return w < 5 ? `hace ${w} sem` : new Date(iso).toLocaleDateString("es-AR", { day: "numeric", month: "short" });
}

export type TopReaction = { id: string; n: number; mine: boolean };

/**
 * The reactions shown as small labels on the media: the most given first (ties keep the catalogue
 * order), at most `max`. `more` is how many reactions are not in that list.
 */
export function topReactions(catalogue: string[], counts: Record<string, number>, mine: string[], max = 3): { top: TopReaction[]; more: number } {
  const all = catalogue
    .map((id, i) => ({ id, i, n: Math.max(0, counts[id] ?? 0), mine: mine.includes(id) }))
    .filter((r) => r.n > 0)
    .sort((a, b) => b.n - a.n || a.i - b.i);
  const top = all.slice(0, max).map(({ id, n, mine }) => ({ id, n, mine }));
  return { top, more: all.slice(max).reduce((t, r) => t + r.n, 0) };
}
