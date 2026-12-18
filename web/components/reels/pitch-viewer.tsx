"use client";

import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, X } from "lucide-react";
import { Dialog as DialogPrimitive } from "radix-ui";
import { useEffect, useRef, useState } from "react";
import { getDeck } from "@/components/reels/deck";
import { ReactionBar, useTapped, type ReelItem, type ReelReaction } from "@/components/reels/feed";
import { EmbedFrame, LinkCard } from "@/components/reels/media";
import { Button } from "@/components/ui/button";
import { parseMedia } from "@/lib/media";

/**
 * The large pitch viewer (Galería). Full screen on phones, a big centred dialog on desktop. A pitch
 * is a list of "pages": the video first (when it has one), then each deck page. The deck renders at
 * the width of the stage, only for the current page and its neighbours. The video loads on tap
 * (spec 006 FR-06). Radix Dialog gives the focus trap, Esc and the accessible dialog role.
 */

function useSize(ref: React.RefObject<HTMLElement | null>) {
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setSize({ w: Math.floor(e.contentRect.width), h: Math.floor(e.contentRect.height) }));
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref]);
  return size;
}

/** Page images render at the stage width, in buckets so a resize does not re-render everything. */
const bucket = (w: number) => Math.min(2400, Math.max(800, Math.ceil((w * (typeof window === "undefined" ? 1 : Math.min(window.devicePixelRatio || 1, 2))) / 400) * 400));

/** Pages of the deck of one pitch: how many, and the image of the ones near `current`. */
function useDeckPages(item: ReelItem, current: number | null, width: number) {
  const id = `${item.team.id}:${item.createdAt}`;
  const [count, setCount] = useState<{ id: string; n: number } | "error" | null>(null);
  const [urls, setUrls] = useState<Record<string, string>>({});
  const w = bucket(width);

  useEffect(() => {
    if (!item.hasDeck) return;
    let live = true;
    getDeck(item.team.id, item.createdAt).then(
      (d) => live && setCount({ id, n: d.numPages }),
      () => live && setCount("error"),
    );
    return () => {
      live = false;
    };
  }, [item.hasDeck, item.team.id, item.createdAt, id]);

  const n = count && count !== "error" && count.id === id ? count.n : null;
  useEffect(() => {
    if (!item.hasDeck || current == null || n == null || width === 0) return;
    let live = true;
    getDeck(item.team.id, item.createdAt).then((d) => {
      // the current page first, then its neighbours
      for (const p of [current, current + 1, current - 1]) {
        if (p < 1 || p > d.numPages) continue;
        d.page(p, w).then(
          (u) => live && setUrls((all) => (all[`${id}#${p}@${w}`] === u ? all : { ...all, [`${id}#${p}@${w}`]: u })),
          () => undefined,
        );
      }
    }, () => undefined);
    return () => {
      live = false;
    };
  }, [item.hasDeck, item.team.id, item.createdAt, id, current, n, w, width]);

  return { count: n, failed: count === "error", url: (p: number) => urls[`${id}#${p}@${w}`] ?? null };
}

export function PitchViewer({
  items,
  openKey,
  reactions,
  busy,
  onToggle,
  onNavigate,
  onClose,
}: {
  items: ReelItem[];
  /** Key of the open pitch, or null when closed. */
  openKey: string | null;
  reactions: ReelReaction[];
  busy: { key: string; id: string } | null;
  onToggle: (item: ReelItem, reaction: string, on: boolean) => void;
  onNavigate: (key: string) => void;
  onClose: () => void;
}) {
  const index = openKey ? items.findIndex((i) => i.key === openKey) : -1;
  const item = index >= 0 ? items[index] : null;
  return (
    <DialogPrimitive.Root open={item != null} onOpenChange={(o) => !o && onClose()}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/85" />
        {item && (
          <Viewer
            key={item.key}
            item={item}
            reactions={reactions}
            busy={busy?.key === item.key ? busy.id : null}
            position={[index + 1, items.length]}
            onToggle={(id, on) => onToggle(item, id, on)}
            prev={index > 0 ? items[index - 1] : null}
            next={index < items.length - 1 ? items[index + 1] : null}
            onNavigate={onNavigate}
          />
        )}
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

function Viewer({
  item,
  reactions,
  busy,
  position,
  onToggle,
  prev,
  next,
  onNavigate,
}: {
  item: ReelItem;
  reactions: ReelReaction[];
  busy: string | null;
  position: [number, number];
  onToggle: (id: string, on: boolean) => void;
  prev: ReelItem | null;
  next: ReelItem | null;
  onNavigate: (key: string) => void;
}) {
  const media = parseMedia(item.url);
  const hasVideo = Boolean(item.url);
  const stage = useRef<HTMLDivElement>(null);
  const { w, h } = useSize(stage);
  const [page, setPage] = useState(0);
  const [tapped, tap] = useTapped();
  const touch = useRef<{ x: number; y: number } | null>(null);

  const deckPage = hasVideo ? page - 1 : page; // 0-based index into the deck, or -1 on the video
  const deck = useDeckPages(item, deckPage >= 0 ? deckPage + 1 : null, w);
  const total = (hasVideo ? 1 : 0) + (item.hasDeck ? (deck.count ?? 1) : 0);
  const last = total - 1;
  const go = (n: number) => setPage(Math.max(0, Math.min(last, n)));

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === "ArrowRight") go(page + 1);
    else if (e.key === "ArrowLeft") go(page - 1);
    else if (e.key === "ArrowDown" && next) onNavigate(next.key);
    else if (e.key === "ArrowUp" && prev) onNavigate(prev.key);
    else return;
    e.preventDefault();
  }

  // the video fits the stage at its own ratio
  const ratio = media?.tall ? 9 / 16 : 16 / 9;
  const vw = Math.min(w, h * ratio);
  const label = deckPage < 0 ? "Video" : "Deck";
  const url = deckPage >= 0 ? deck.url(deckPage + 1) : null;

  return (
    <DialogPrimitive.Content
      aria-describedby={undefined}
      onKeyDown={onKeyDown}
      className="fixed inset-0 z-[60] flex h-dvh flex-col bg-background text-foreground outline-none sm:inset-auto sm:top-1/2 sm:left-1/2 sm:h-[90vh] sm:w-[90vw] sm:max-w-[1600px] sm:-translate-x-1/2 sm:-translate-y-1/2 sm:rounded-xl sm:border"
    >
      <header className="flex items-center gap-2 border-b px-3 py-2 sm:px-4">
        <Button variant="ghost" size="icon-sm" disabled={!prev} onClick={() => prev && onNavigate(prev.key)} title={prev ? `Pitch anterior: ${prev.team.name}` : undefined}>
          <ChevronsLeft aria-hidden />
          <span className="sr-only">Pitch anterior{prev ? `: ${prev.team.name}` : ""}</span>
        </Button>
        <div className="min-w-0 flex-1 text-center leading-tight">
          <DialogPrimitive.Title className="truncate font-medium">{item.team.name}</DialogPrimitive.Title>
          <p className="truncate text-sm text-muted-foreground">
            {item.vertical ? `${item.vertical.name_es} · ` : ""}
            <span className="num">
              Pitch {position[0]} de {position[1]}
            </span>
          </p>
        </div>
        <Button variant="ghost" size="icon-sm" disabled={!next} onClick={() => next && onNavigate(next.key)} title={next ? `Pitch siguiente: ${next.team.name}` : undefined}>
          <ChevronsRight aria-hidden />
          <span className="sr-only">Pitch siguiente{next ? `: ${next.team.name}` : ""}</span>
        </Button>
        <DialogPrimitive.Close asChild>
          <Button variant="ghost" size="icon-sm">
            <X aria-hidden />
            <span className="sr-only">Cerrar</span>
          </Button>
        </DialogPrimitive.Close>
      </header>

      <div
        ref={stage}
        className="relative min-h-0 flex-1 bg-muted"
        onTouchStart={(e) => (touch.current = { x: e.touches[0].clientX, y: e.touches[0].clientY })}
        onTouchEnd={(e) => {
          const t = touch.current;
          touch.current = null;
          if (!t) return;
          const dx = e.changedTouches[0].clientX - t.x;
          const dy = e.changedTouches[0].clientY - t.y;
          if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) go(page + (dx < 0 ? 1 : -1));
        }}
      >
        {deckPage < 0 ? (
          media?.embed ? (
            <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 overflow-hidden" style={{ width: vw || "100%", height: vw ? vw / ratio : "100%" }}>
              <EmbedFrame key="video" media={media} title={`Pitch de ${item.team.name}`} autoFocus />
            </div>
          ) : (
            <LinkCard media={media} url={item.url ?? ""} />
          )
        ) : url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img key={url} src={url} alt={`Deck de ${item.team.name}, página ${deckPage + 1} de ${deck.count ?? "?"}`} className="absolute inset-0 m-auto max-h-full max-w-full object-contain" draggable={false} />
        ) : (
          <p className="absolute inset-0 grid place-items-center p-6 text-center text-muted-foreground" role="status">
            {deck.failed ? "No pudimos mostrar el deck. Probá abrirlo en PDF desde la tarjeta." : "Cargando la página…"}
          </p>
        )}
        {total > 1 && page > 0 && (
          <Button variant="secondary" size="icon-lg" className="absolute top-1/2 left-2 -translate-y-1/2 rounded-full" onClick={() => go(page - 1)}>
            <ChevronLeft aria-hidden />
            <span className="sr-only">Página anterior</span>
          </Button>
        )}
        {total > 1 && page < last && (
          <Button variant="secondary" size="icon-lg" className="absolute top-1/2 right-2 -translate-y-1/2 rounded-full" onClick={() => go(page + 1)}>
            <ChevronRight aria-hidden />
            <span className="sr-only">Página siguiente</span>
          </Button>
        )}
        {total > 1 && (
          <p className="num absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full border bg-background/90 px-3 py-1 text-sm" aria-live="polite">
            {page + 1} / {total} <span className="font-sans text-muted-foreground">· {label}</span>
          </p>
        )}
      </div>

      <footer className="max-h-[38dvh] space-y-2 overflow-y-auto border-t px-3 py-3 sm:max-h-none sm:px-4">
        <ReactionBar
          item={item}
          reactions={reactions}
          busy={busy}
          tapped={tapped}
          onReact={(id, on) => {
            if (on) tap(id);
            onToggle(id, on);
          }}
        />
        {item.caption && <p className="line-clamp-2 break-words">{item.caption}</p>}
        <p className="hidden text-sm text-muted-foreground sm:block">
          ← → cambian de página · ↑ ↓ cambian de pitch · Esc cierra
        </p>
      </footer>
    </DialogPrimitive.Content>
  );
}
