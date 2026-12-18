"use client";

import { ExternalLink, FileText, Play } from "lucide-react";
import { startTransition, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { deckBlob } from "@/components/reels/deck";
import { EmbedFrame, frameClass, LinkCard, PitchCover } from "@/components/reels/media";
import { Button } from "@/components/ui/button";
import { parseMedia, timeAgo, topReactions } from "@/lib/media";
import { cn } from "@/lib/utils";

/**
 * The feed shared by Social and Galería: a normal scrolling column of cards, one item each. Header
 * (avatar, team, vertical, platform), media, reactions, caption, time. It only draws: the pages own
 * the data, the endpoints and the reaction calls.
 */

export type ReelItem = {
  key: string;
  team: { id: string; name: string };
  vertical: { name_es: string; accent: string } | null;
  /** Spanish label of the item type ("Pitch", "Reel"…). */
  kind: string;
  own: boolean;
  caption: string;
  /** A link to embed (the video of a pitch, or the post URL). */
  url: string | null;
  /** The team's published deck: shown in the pitch viewer after the video. */
  hasDeck: boolean;
  createdAt: string;
  reactions: Record<string, number>;
  mine: string[];
  /** Extra control for the header (e.g. "Retirar"). */
  action?: React.ReactNode;
};
export type ReelReaction = { id: string; label: string };

/** Minute-resolution clock for "hace 2 h". Null until mounted, so server and client markup agree. */
function useMinute(): number | null {
  const [t, setT] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => startTransition(() => setT(Date.now()));
    tick();
    const i = setInterval(tick, 60_000);
    return () => clearInterval(i);
  }, []);
  return t;
}

/** True once the card is within one screen of the viewport (then it stays true). */
function useNear(ref: React.RefObject<HTMLElement | null>) {
  const [near, setNear] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => e.isIntersecting && (setNear(true), io.disconnect()), { rootMargin: "100% 0px" });
    io.observe(el);
    return () => io.disconnect();
  }, [ref]);
  return near;
}

const initials = (name: string) =>
  name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w.charAt(0).toUpperCase())
    .join("");

/** The reactions of the item as small labels in a corner of the media. Never takes pointer events. */
function Tags({ item, reactions, fresh }: { item: ReelItem; reactions: ReelReaction[]; fresh: string | null }) {
  const label = (id: string) => reactions.find((r) => r.id === id)?.label ?? id;
  const { top, more } = topReactions(reactions.map((r) => r.id), item.reactions, item.mine);
  if (top.length === 0) return null;
  return (
    <div className="pointer-events-none absolute top-2 left-2 z-10 flex max-w-[calc(100%-1rem)] flex-wrap gap-1" aria-hidden>
      {top.map((t) => (
        <span key={t.id} className={cn("rounded-full border bg-background/90 px-2 py-0.5 text-sm", t.mine ? "border-section text-foreground" : "text-muted-foreground", fresh === t.id && "tag-in")}>
          {label(t.id)} <span className="num">{t.n}</span>
        </span>
      ))}
      {more > 0 && <span className="num rounded-full border bg-background/90 px-2 py-0.5 text-sm text-muted-foreground">+{more}</span>}
    </div>
  );
}

/** The reaction chips of one item, shared by the card and the pitch viewer. */
export function ReactionBar({ item, reactions, busy, tapped, onReact }: { item: ReelItem; reactions: ReelReaction[]; busy: string | null; tapped: string | null; onReact: (id: string, on: boolean) => void }) {
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2" role="group" aria-label="Reacciones">
        {reactions.map((r) => {
          const count = item.reactions[r.id] ?? 0;
          const on = item.mine.includes(r.id);
          return (
            <Button
              key={r.id}
              type="button"
              variant="outline"
              size="sm"
              aria-pressed={on}
              disabled={item.own || busy === r.id}
              onClick={() => onReact(r.id, !on)}
              className={cn(on && "border-section bg-section text-background hover:bg-section/85 hover:text-background dark:border-section dark:bg-section dark:hover:bg-section/85", tapped === r.id && "chip-tap")}
            >
              {r.label}
              <span className="num">{count}</span>
              {on && <span className="sr-only">(tu reacción)</span>}
            </Button>
          );
        })}
      </div>
      {item.own && <p className="text-sm text-muted-foreground">Es de tu equipo: acá solo ves las reacciones.</p>}
    </div>
  );
}

/** Which reaction was just tapped, for the 200 ms feedback. Nothing when the viewer prefers reduced motion. */
export function useTapped(): [string | null, (id: string) => void] {
  const [tapped, setTapped] = useState<string | null>(null);
  return [
    tapped,
    (id) => {
      if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      setTapped(id);
      window.setTimeout(() => setTapped((t) => (t === id ? null : t)), 400);
    },
  ];
}

function ReelCard({
  item,
  reactions,
  busy,
  now,
  onToggle,
  onOpen,
}: {
  item: ReelItem;
  reactions: ReelReaction[];
  busy: string | null;
  now: number | null;
  onToggle: (id: string, on: boolean) => void;
  /** Gallery: the media is a cover that opens the viewer. */
  onOpen?: () => void;
}) {
  const root = useRef<HTMLElement>(null);
  const near = useNear(root);
  const [more, setMore] = useState(false);
  const [tapped, tap] = useTapped();
  const media = useMemo(() => parseMedia(item.url), [item.url]);
  const embeddable = media?.embed != null;

  const inline = embeddable && media ? <EmbedFrame media={media} title={`${item.kind} de ${item.team.name}`} /> : item.url ? <LinkCard media={media} url={item.url} /> : null;
  const hasMedia = onOpen ? Boolean(item.url || item.hasDeck) : inline != null;

  function react(id: string, on: boolean) {
    if (on) tap(id);
    onToggle(id, on);
  }

  async function openDeck() {
    try {
      window.open(URL.createObjectURL(await deckBlob(item.team.id)), "_blank", "noopener");
    } catch {
      toast.error("No se pudo abrir el deck.");
    }
  }

  const platform = media?.label ?? (item.hasDeck ? "Deck" : "");
  const platformName = media && media.label !== "Link" ? media.label : media?.host;
  const long = item.caption.length > 90;
  const ago = now == null ? "" : timeAgo(item.createdAt, now);

  return (
    <article ref={root} data-reel={item.key} aria-label={`${item.kind} de ${item.team.name}`} className="-mx-4 overflow-hidden border-y bg-surface sm:mx-0 sm:rounded-xl sm:border">
      <header className="flex items-center gap-3 px-4 py-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-full border bg-muted text-sm font-medium" aria-hidden>
          {initials(item.team.name)}
        </span>
        <div className="min-w-0 flex-1 leading-tight">
          <p className="truncate font-medium">
            {item.team.name}
            {item.own && <span className="ml-2 text-sm font-normal text-muted-foreground">Tu equipo</span>}
          </p>
          {item.vertical && <p className="truncate text-sm text-muted-foreground">{item.vertical.name_es}</p>}
        </div>
        {platform && <span className="shrink-0 text-sm text-muted-foreground">{platform}</span>}
        {media?.openUrl && (
          <Button variant="ghost" size="icon-sm" asChild>
            <a href={media.openUrl} target="_blank" rel="noopener noreferrer" title={`Abrir en ${platformName}`}>
              <ExternalLink aria-hidden />
              <span className="sr-only">Abrir en {platformName} (se abre en otra pestaña)</span>
            </a>
          </Button>
        )}
        {item.hasDeck && (
          <Button variant="ghost" size="icon-sm" onClick={openDeck} title="Abrir el deck en PDF">
            <FileText aria-hidden />
            <span className="sr-only">Abrir el deck en PDF</span>
          </Button>
        )}
        {item.action}
      </header>

      {hasMedia && (
        <div className={cn("relative overflow-hidden bg-muted", !onOpen && frameClass(media))}>
          {onOpen ? <PitchCover media={media} teamId={item.team.id} version={item.createdAt} hasDeck={item.hasDeck} near={near} onOpen={onOpen} /> : inline}
          <Tags item={item} reactions={reactions} fresh={tapped} />
        </div>
      )}

      <div className="space-y-2.5 px-4 pt-3 pb-4">
        {onOpen && (
          <Button className="w-full sm:w-auto" onClick={onOpen}>
            <Play className="fill-current" aria-hidden /> Ver pitch
            <span className="sr-only"> de {item.team.name}</span>
          </Button>
        )}
        <ReactionBar item={item} reactions={reactions} busy={busy} tapped={tapped} onReact={react} />
        {item.caption && (
          <div>
            <p className={cn("break-words whitespace-pre-line", !more && "line-clamp-2")}>
              <span className="font-semibold">{item.team.name}</span> {item.caption}
            </p>
            {long && (
              <Button variant="link" size="xs" className="h-auto p-0 text-muted-foreground hover:text-foreground" aria-expanded={more} onClick={() => setMore(!more)}>
                {more ? "ver menos" : "ver más"}
              </Button>
            )}
          </div>
        )}
        <p className="text-sm text-muted-foreground">{[ago, item.kind].filter(Boolean).join(" · ")}</p>
      </div>
    </article>
  );
}

export function ReelsFeed({
  items,
  reactions,
  busy,
  onToggle,
  onOpen,
}: {
  items: ReelItem[];
  reactions: ReelReaction[];
  /** The item key and reaction id being saved. */
  busy: { key: string; id: string } | null;
  onToggle: (item: ReelItem, reaction: string, on: boolean) => void;
  /** Gallery: opens the pitch viewer on this item. */
  onOpen?: (item: ReelItem) => void;
}) {
  const now = useMinute();
  return (
    <div role="feed" aria-label="Feed" className="mx-auto w-full max-w-xl space-y-4">
      {items.map((it) => (
        <ReelCard key={it.key} item={it} reactions={reactions} busy={busy?.key === it.key ? busy.id : null} now={now} onToggle={(id, on) => onToggle(it, id, on)} onOpen={onOpen ? () => onOpen(it) : undefined} />
      ))}
    </div>
  );
}

/** Placeholder card while the feed loads. */
export function ReelsSkeleton() {
  return (
    <div className="mx-auto w-full max-w-xl" role="status" aria-label="Cargando">
      <div className="-mx-4 overflow-hidden border-y bg-surface sm:mx-0 sm:rounded-xl sm:border">
        <div className="flex items-center gap-3 px-4 py-3">
          <span className="size-9 animate-pulse rounded-full bg-muted" />
          <span className="h-4 w-32 animate-pulse rounded bg-muted" />
        </div>
        <div className="aspect-video animate-pulse bg-muted" />
        <div className="flex gap-2 px-4 py-4">
          {[0, 1, 2].map((i) => (
            <span key={i} className="h-9 w-24 animate-pulse rounded-lg bg-muted" />
          ))}
        </div>
      </div>
    </div>
  );
}

/** The publish action: a normal button in the page's section accent. */
export function PublishButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <Button onClick={onClick} className="bg-section text-background hover:bg-section/85">
      {label}
    </Button>
  );
}
