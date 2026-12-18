"use client";

import { ExternalLink, FileText, Plus } from "lucide-react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { Carousel, useDeckPages } from "@/components/reels/carousel";
import { deckBlob } from "@/components/reels/deck";
import { EmbedFrame, LinkCard } from "@/components/reels/media";
import { Sticker, stickerColor } from "@/components/reels/stickers";
import { dateTime } from "@/lib/format";
import { parseMedia, placeStickers } from "@/lib/media";
import { cn } from "@/lib/utils";

/**
 * The reels feed shared by Social and Galería: one item per card, vertical snap scroll, media in the
 * middle, stickers stuck on the media, a reactions bar at the bottom. It only draws: the pages own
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
  /** The team's published deck is shown as the slides after the video. */
  hasDeck: boolean;
  createdAt: string;
  reactions: Record<string, number>;
  mine: string[];
  /** Extra control for the header (e.g. "Retirar"). */
  action?: React.ReactNode;
};
export type ReelReaction = { id: string; label: string };

const reduced = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The feed fills the viewport from where it starts, so each card is exactly one screen. */
function useFillHeight(ref: React.RefObject<HTMLElement | null>) {
  const [h, setH] = useState<number | null>(null);
  useLayoutEffect(() => {
    const measure = () => {
      const el = ref.current;
      if (!el) return;
      const top = el.getBoundingClientRect().top + window.scrollY;
      const gap = window.matchMedia("(min-width: 1024px)").matches ? 16 : 0;
      setH(Math.max(420, Math.round(window.innerHeight - top - gap)));
    };
    measure();
    window.addEventListener("resize", measure);
    const ro = new ResizeObserver(measure);
    ro.observe(document.body);
    return () => {
      window.removeEventListener("resize", measure);
      ro.disconnect();
    };
  }, [ref]);
  return h;
}

function useNear(ref: React.RefObject<HTMLElement | null>) {
  const [near, setNear] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => e.isIntersecting && (setNear(true), io.disconnect()), {
      root: el.closest("[data-reels-root]"),
      rootMargin: "100% 0px",
    });
    io.observe(el);
    return () => io.disconnect();
  }, [ref]);
  return near;
}

function Burst({ id, seed }: { id: string; seed: number }) {
  const sparks = Array.from({ length: 14 }, (_, i) => ({ a: i * (360 / 14) + (seed % 7), d: 110 + ((seed * (i + 3)) % 90) }));
  return (
    <div className="burst" aria-hidden style={{ "--stk": stickerColor(id) } as React.CSSProperties}>
      <span className="burst-flash" />
      <span className="burst-ring" />
      <span className="burst-ring r2" />
      {sparks.map((s, i) => (
        <span key={i} className="burst-spark" style={{ "--a": `${s.a}deg`, "--d": `${s.d}px` } as React.CSSProperties} />
      ))}
      <Sticker id={id} size={160} className="burst-big" />
    </div>
  );
}

function ReelCard({
  item,
  index,
  total,
  reactions,
  busy,
  onToggle,
}: {
  item: ReelItem;
  index: number;
  total: number;
  reactions: ReelReaction[];
  busy: string | null;
  onToggle: (id: string, on: boolean) => void;
}) {
  const root = useRef<HTMLElement>(null);
  const near = useNear(root);
  const [burst, setBurst] = useState<{ id: string; k: number } | null>(null);
  const [slap, setSlap] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const shots = useRef(0);
  const media = useMemo(() => parseMedia(item.url), [item.url]);
  const embeddable = media?.embed != null;
  const deck = useDeckPages(item.hasDeck ? item.team.id : null, item.createdAt, near);

  const slides: React.ReactNode[] = [];
  const labels: string[] = [];
  if (item.url) {
    slides.push(embeddable && media ? <EmbedFrame key="v" media={media} title={`${item.kind} de ${item.team.name}`} /> : <LinkCard key="v" media={media} url={item.url} caption={item.caption} />);
    labels.push("Video");
  }
  if (item.hasDeck) {
    if (deck.pages.length === 0)
      slides.push(
        <div key="d0" className="grid size-full place-items-center bg-zinc-950 p-6 text-center text-white/70" role="status">
          {deck.state === "error" ? "No pudimos mostrar el deck. Probá abrirlo en PDF." : "Preparando el deck…"}
        </div>,
      );
    deck.pages.forEach((src, n) => {
      slides.push(
        <div key={`d${n}`} className="grid size-full place-items-center bg-zinc-950">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={src} alt={`Deck de ${item.team.name}, página ${n + 1}`} className="max-h-full max-w-full object-contain" draggable={false} />
        </div>,
      );
    });
    if (deck.pages.length === 0) labels.push("Deck");
    else deck.pages.forEach((_, n) => labels.push(`Deck, página ${n + 1}`));
  }

  const { placed, more: extra } = placeStickers(item.key, reactions.map((r) => r.id), item.reactions, item.mine);

  function react(id: string, on: boolean) {
    if (on) {
      if (!reduced()) setBurst({ id, k: ++shots.current });
      setSlap(id);
      window.setTimeout(() => setBurst((b) => (b && b.id === id ? null : b)), 1000);
      window.setTimeout(() => setSlap((s) => (s === id ? null : s)), 2200);
    }
    onToggle(id, on);
  }

  async function openDeck() {
    try {
      window.open(URL.createObjectURL(await deckBlob(item.team.id)), "_blank", "noopener");
    } catch {
      toast.error("No se pudo abrir el deck.");
    }
  }

  const long = item.caption.length > 110;
  const showCaption = item.caption && (embeddable || !item.url || item.hasDeck);
  const accent = item.vertical?.accent ?? "#ff2bd6";

  return (
    <article ref={root} data-reel={item.key} aria-posinset={index + 1} aria-setsize={total} aria-label={`${item.kind} de ${item.team.name}`} className="reels-card relative flex h-full flex-col overflow-hidden bg-black text-white">
      <header className="relative z-10 flex items-center gap-2.5 bg-gradient-to-b from-white/[0.07] to-transparent px-3 py-2">
        <span className="grid size-9 shrink-0 place-items-center rounded-full border text-sm font-semibold" style={{ borderColor: accent, color: accent, boxShadow: `0 0 10px ${accent}66` }} aria-hidden>
          {item.team.name.trim().charAt(0).toUpperCase()}
        </span>
        <div className="min-w-0 flex-1 leading-tight">
          <p className="truncate font-medium">
            {item.team.name}
            {item.own && <span className="ml-2 text-xs font-normal text-white/60">Tu equipo</span>}
          </p>
          <p className="truncate text-xs text-white/60">
            {item.vertical && (
              <>
                <span className="mr-1 inline-block size-1.5 rounded-full align-middle" style={{ background: accent }} aria-hidden />
                {item.vertical.name_es} ·{" "}
              </>
            )}
            {item.kind} · <span className="num">{dateTime(item.createdAt)}</span>
          </p>
        </div>
        {media?.openUrl && (
          <a href={media.openUrl} target="_blank" rel="noopener noreferrer" className="grid size-9 shrink-0 place-items-center rounded-full text-white/70 hover:bg-white/10 hover:text-white" title={`Abrir en ${media.label === "Link" ? media.host : media.label}`}>
            <ExternalLink className="size-4" aria-hidden />
            <span className="sr-only">Abrir en {media.label === "Link" ? media.host : media.label} (se abre en otra pestaña)</span>
          </a>
        )}
        {item.hasDeck && (
          <button type="button" onClick={openDeck} className="grid size-9 shrink-0 place-items-center rounded-full text-white/70 hover:bg-white/10 hover:text-white" title="Abrir el deck en PDF">
            <FileText className="size-4" aria-hidden />
            <span className="sr-only">Abrir el deck en PDF</span>
          </button>
        )}
        {item.action}
      </header>

      <div className="relative min-h-0 flex-1 overflow-hidden">
        {slides.length > 0 ? <Carousel slides={slides} labels={labels} /> : <LinkCard media={null} url="" caption={item.caption} />}
        {/* stickers already given: stuck on the edges, never on the centre or the controls */}
        <div className="pointer-events-none absolute inset-0 z-10" aria-hidden>
          {placed.map((p) => (
            <span
              key={`${p.id}-${p.n}`}
              className={cn("stk-on-media absolute block", slap === p.id && p.n === 0 && "stk-slap")}
              style={{ left: `${p.x}%`, top: `${p.y}%`, "--rot": `${p.rot}deg` } as React.CSSProperties}
            >
              <Sticker id={p.id} size={44} on={p.mine} delay={(p.x % 5) * 0.4} />
            </span>
          ))}
          {extra > 0 && <span className="num absolute top-[84%] left-2 rounded-full border border-white/30 bg-black/70 px-2 py-0.5 text-xs">+{extra}</span>}
        </div>
        {burst && <Burst key={burst.k} id={burst.id} seed={burst.k} />}
      </div>

      <footer className="relative z-10 space-y-2 bg-gradient-to-t from-black via-black/95 to-black/60 px-3 pt-2 pb-3">
        {showCaption && (
          <p className={cn("text-sm break-words whitespace-pre-line text-white/90", "pr-12 sm:pr-0", !more && "line-clamp-2")}>
            {item.caption}
            {long && (
              <button type="button" onClick={() => setMore(!more)} className="ml-1.5 font-medium text-white/60 underline underline-offset-2 hover:text-white">
                {more ? "Ver menos" : "Ver más"}
              </button>
            )}
          </p>
        )}
        <div className="grid gap-1.5" style={{ gridTemplateColumns: `repeat(${reactions.length}, minmax(0, 1fr))` }} role="group" aria-label="Reacciones">
          {reactions.map((r, n) => {
            const count = item.reactions[r.id] ?? 0;
            const on = item.mine.includes(r.id);
            return (
              <button
                key={r.id}
                type="button"
                aria-pressed={on}
                disabled={item.own || busy === r.id}
                onClick={() => react(r.id, !on)}
                className={cn(
                  "stk-btn flex min-w-0 flex-col items-center gap-0.5 rounded-xl border px-0 pt-1.5 pb-1 text-center transition-colors disabled:cursor-default",
                  on ? "border-white/70 bg-white/15" : "border-white/10 bg-white/[0.04] enabled:hover:bg-white/10",
                  busy === r.id && "opacity-60",
                )}
                style={on ? { boxShadow: `0 0 12px ${stickerColor(r.id)}88` } : undefined}
              >
                <Sticker id={r.id} size={36} on={on} delay={n * 0.35} />
                <span className={cn("w-full text-[9.5px] leading-[1.1] text-white/85 sm:text-[11px]", reactions.length > 4 ? "min-h-[3.3em] sm:min-h-[2.2em]" : "min-h-[2.2em]")}>{r.label}</span>
                <span className="num text-xs font-semibold">
                  {count}
                  {on && <span className="sr-only"> (tu reacción)</span>}
                </span>
              </button>
            );
          })}
        </div>
        {item.own && <p className="text-center text-xs text-white/60">Es de tu equipo: acá solo ves las reacciones.</p>}
      </footer>
    </article>
  );
}

export function ReelsFeed({
  items,
  reactions,
  busy,
  onToggle,
}: {
  items: ReelItem[];
  reactions: ReelReaction[];
  /** The item key and reaction id being saved. */
  busy: { key: string; id: string } | null;
  onToggle: (item: ReelItem, reaction: string, on: boolean) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const height = useFillHeight(box);

  function onKeyDown(e: React.KeyboardEvent<HTMLDivElement>) {
    const t = e.target as HTMLElement;
    if (t.closest("input, textarea, select, [role=dialog], iframe, [aria-roledescription=carrusel]") && (e.key === "ArrowLeft" || e.key === "ArrowRight")) return;
    if (t.closest("input, textarea, select, [role=dialog]")) return;
    const dir = e.key === "ArrowDown" || e.key === "PageDown" ? 1 : e.key === "ArrowUp" || e.key === "PageUp" ? -1 : 0;
    if (!dir) return;
    e.preventDefault();
    const el = e.currentTarget;
    el.scrollTo({ top: Math.round(el.scrollTop / el.clientHeight + dir) * el.clientHeight, behavior: reduced() ? "auto" : "smooth" });
  }

  return (
    <div
      ref={box}
      role="feed"
      aria-label="Feed"
      aria-busy={false}
      tabIndex={0}
      data-reels-root
      onKeyDown={onKeyDown}
      style={{ height: height ?? "70dvh" }}
      className="reels-scroll -mx-4 overflow-y-auto bg-black outline-none focus-visible:ring-2 focus-visible:ring-white/60 sm:mx-auto sm:max-w-[460px] sm:rounded-2xl sm:border sm:border-white/15 sm:shadow-[0_0_40px_rgb(155_92_255/0.18)]"
    >
      {items.map((it, i) => (
        <div key={it.key} className="reels-card h-full">
          <ReelCard item={it} index={i} total={items.length} reactions={reactions} busy={busy?.key === it.key ? busy.id : null} onToggle={(id, on) => onToggle(it, id, on)} />
        </div>
      ))}
    </div>
  );
}

/** Placeholder card while the feed loads. */
export function ReelsSkeleton() {
  const box = useRef<HTMLDivElement>(null);
  const height = useFillHeight(box);
  return (
    <div ref={box} style={{ height: height ?? "70dvh" }} className="-mx-4 flex flex-col justify-between overflow-hidden bg-black sm:mx-auto sm:max-w-[460px] sm:rounded-2xl sm:border sm:border-white/15" role="status" aria-label="Cargando">
      <div className="flex items-center gap-2.5 p-3">
        <span className="size-9 animate-pulse rounded-full bg-white/10" />
        <span className="h-4 w-32 animate-pulse rounded bg-white/10" />
      </div>
      <div className="mx-3 aspect-video animate-pulse rounded-lg bg-gradient-to-br from-fuchsia-900/30 to-cyan-900/30" />
      <div className="grid grid-cols-4 gap-1.5 p-3">
        {[0, 1, 2, 3].map((i) => (
          <span key={i} className="h-24 animate-pulse rounded-xl bg-white/[0.06]" />
        ))}
      </div>
    </div>
  );
}

/** Floating on phones, in the header slot on desktop: the button that opens a publish dialog. */
export function PublishButton({ label, onClick, floating = false }: { label: string; onClick: () => void; floating?: boolean }) {
  if (floating)
    return (
      <button
        type="button"
        onClick={onClick}
        aria-label={label}
        className="fixed right-3 bottom-[8.25rem] z-40 grid size-12 place-items-center rounded-full bg-gradient-to-br from-fuchsia-500 to-violet-600 text-white shadow-[0_0_22px_rgb(217_70_239/0.7)] transition-transform active:scale-90 sm:hidden"
      >
        <Plus className="size-6" aria-hidden />
      </button>
    );
  return (
    <button
      type="button"
      onClick={onClick}
      className="hidden h-10 items-center gap-2 rounded-full bg-gradient-to-r from-fuchsia-500 to-violet-600 px-5 font-medium text-white shadow-[0_0_18px_rgb(217_70_239/0.5)] transition-transform hover:scale-[1.03] active:scale-95 sm:inline-flex"
    >
      <Plus className="size-4" aria-hidden /> {label}
    </button>
  );
}
