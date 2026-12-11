"use client";

import { ExternalLink } from "lucide-react";
import { dateTime } from "@/lib/format";
import type { FeedPost, Sticker, Vertical } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * One social-tab post (spec 003 FR-08, FR-09), shared by the team feed and the jury panel.
 * The link always opens outside the app: never embedded, never fetched (design §6).
 */

export const POST_KIND_ES: Record<string, string> = { reel: "Reel", video: "Video", post: "Post" };

/** The feed may carry the vertical object, its id or nothing; resolve it against `GET /verticals`. */
export function postVertical(v: FeedPost["team"]["vertical"], all: Vertical[]): Pick<Vertical, "id" | "name_es" | "accent"> | null {
  if (!v) return null;
  const id = typeof v === "string" ? v : v.id;
  return all.find((x) => x.id === id) ?? (typeof v === "string" ? null : v);
}

function host(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

export function PostCard({
  post,
  stickers,
  verticals,
  own = false,
  readOnly = false,
  busy,
  onToggle,
  action,
  compact = false,
}: {
  post: FeedPost;
  stickers: Sticker[];
  verticals: Vertical[];
  /** The viewer's team wrote it: counts only, no sticker buttons (FR-09). */
  own?: boolean;
  /** Jury view: counts only. */
  readOnly?: boolean;
  /** Sticker id being saved, to disable that button. */
  busy?: string | null;
  onToggle?: (sticker: string, on: boolean) => void;
  /** Extra control in the header (e.g. "Retirar"). */
  action?: React.ReactNode;
  compact?: boolean;
}) {
  const vertical = postVertical(post.team.vertical, verticals);
  const interactive = !own && !readOnly && onToggle != null;
  const shown = interactive ? stickers : stickers.filter((s) => (post.reactions[s.id] ?? 0) > 0);

  return (
    <article className={cn("rounded-xl border bg-surface", compact ? "space-y-2.5 p-3.5" : "space-y-3 p-4 sm:p-5")}>
      <header className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="min-w-0 truncate font-medium">{post.team.name}</span>
        {vertical && (
          <span className="flex h-6 items-center gap-1.5 rounded-full border px-2 text-sm text-muted-foreground">
            <span className="size-1.5 rounded-full" style={{ background: vertical.accent }} aria-hidden />
            {vertical.name_es}
          </span>
        )}
        {own && <span className="text-sm text-muted-foreground">· Tu equipo</span>}
        <span className="ml-auto flex items-center gap-2">
          <span className="num text-sm text-faint">{dateTime(post.created_at)}</span>
          {action}
        </span>
      </header>

      {post.caption && <p className="break-words whitespace-pre-line">{post.caption}</p>}

      <a
        href={post.url}
        target="_blank"
        rel="noopener noreferrer"
        className="flex min-w-0 items-center gap-2.5 rounded-lg border bg-surface-2 px-3 py-2.5 transition-colors hover:border-input"
      >
        <span className="shrink-0 rounded-md border px-1.5 text-sm font-medium">{POST_KIND_ES[post.kind] ?? post.kind}</span>
        <span className="min-w-0 flex-1 truncate text-sm text-muted-foreground">{host(post.url)}</span>
        <ExternalLink className="size-4 shrink-0 text-muted-foreground" aria-hidden />
        <span className="sr-only">(se abre en otra pestaña)</span>
      </a>

      {shown.length > 0 ? (
        <div className="flex flex-wrap gap-2" aria-label="Reacciones">
          {shown.map((s) => {
            const n = post.reactions[s.id] ?? 0;
            const on = post.mine.includes(s.id);
            if (!interactive)
              return (
                <span key={s.id} className="flex h-8 items-center gap-1.5 rounded-full border px-2.5 text-sm" title={s.label_es}>
                  <span aria-hidden>{s.emoji}</span>
                  <span className="sr-only">{s.label_es}:</span>
                  <span className="num">{n}</span>
                </span>
              );
            return (
              <button
                key={s.id}
                type="button"
                aria-pressed={on}
                disabled={busy === s.id}
                onClick={() => onToggle(s.id, !on)}
                title={on ? `Sacar «${s.label_es}»` : s.label_es}
                className={cn(
                  "flex h-9 items-center gap-1.5 rounded-full border px-3 text-sm transition-colors disabled:opacity-60",
                  on ? "border-primary bg-primary-soft text-primary" : "bg-surface text-muted-foreground hover:bg-muted hover:text-foreground",
                )}
              >
                <span aria-hidden>{s.emoji}</span>
                <span className="sr-only sm:not-sr-only">{s.label_es}</span>
                <span className="num">{n}</span>
              </button>
            );
          })}
        </div>
      ) : (
        !interactive && <p className="text-sm text-faint">Sin reacciones todavía.</p>
      )}
    </article>
  );
}
