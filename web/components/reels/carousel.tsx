"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { loadDeck } from "@/components/reels/deck";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/**
 * The slides of one item: the video first, then the deck pages, like a multi-photo post. `aspect`
 * fixes the height of the slides (omit it for a card that sizes itself); `overlay` sits on the media.
 */
export function Carousel({ slides, labels, aspect, overlay }: { slides: React.ReactNode[]; labels: string[]; aspect?: string; overlay?: React.ReactNode }) {
  const track = useRef<HTMLDivElement>(null);
  const [i, setI] = useState(0);

  const go = useCallback((n: number) => {
    const el = track.current;
    if (!el) return;
    el.scrollTo({ left: n * el.clientWidth, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, []);

  useEffect(() => {
    const el = track.current;
    if (!el) return;
    const onScroll = () => setI(Math.round(el.scrollLeft / Math.max(1, el.clientWidth)));
    el.addEventListener("scroll", onScroll, { passive: true });
    return () => el.removeEventListener("scroll", onScroll);
  }, []);

  const many = slides.length > 1;
  return (
    <div
      role={many ? "group" : undefined}
      aria-roledescription={many ? "carrusel" : undefined}
      aria-label={many ? "Pitch: video y deck" : undefined}
      onKeyDown={(e) => {
        if (!many) return;
        if (e.key === "ArrowRight" && i < slides.length - 1) {
          e.preventDefault();
          go(i + 1);
        }
        if (e.key === "ArrowLeft" && i > 0) {
          e.preventDefault();
          go(i - 1);
        }
      }}
    >
      <div className="relative overflow-hidden bg-muted">
        <div ref={track} className={cn("reels-track flex overflow-x-auto", aspect)}>
          {slides.map((s, n) => (
            <div key={n} className="h-full w-full shrink-0 snap-center" role={many ? "group" : undefined} aria-roledescription={many ? "diapositiva" : undefined} aria-label={many ? `${n + 1} de ${slides.length}: ${labels[n]}` : undefined}>
              {s}
            </div>
          ))}
        </div>
        {overlay}
        {many && i > 0 && (
          <Button type="button" variant="secondary" size="icon-sm" className="absolute top-1/2 left-2 -translate-y-1/2 rounded-full" onClick={() => go(i - 1)} aria-label="Anterior">
            <ChevronLeft aria-hidden />
          </Button>
        )}
        {many && i < slides.length - 1 && (
          <Button type="button" variant="secondary" size="icon-sm" className="absolute top-1/2 right-2 -translate-y-1/2 rounded-full" onClick={() => go(i + 1)} aria-label="Siguiente">
            <ChevronRight aria-hidden />
          </Button>
        )}
      </div>
      {many && (
        <div className="flex justify-center gap-1.5 pt-2.5" aria-hidden>
          {slides.map((_, n) => (
            <span key={n} className={cn("size-1.5 rounded-full transition-colors", n === i ? "bg-foreground" : "bg-faint/60")} />
          ))}
        </div>
      )}
    </div>
  );
}

/** Deck pages as they render. Returns the page URLs so far; the carousel grows as pages arrive. */
export function useDeckPages(teamId: string | null, version: string, near: boolean) {
  const [pages, setPages] = useState<string[]>([]);
  const [state, setState] = useState<"idle" | "done" | "error">("idle");
  useEffect(() => {
    if (!teamId || !near) return;
    let live = true;
    loadDeck(teamId, version, (urls) => live && setPages(urls)).then(
      (urls) => {
        if (!live) return;
        setPages(urls);
        setState("done");
      },
      () => live && setState("error"),
    );
    return () => {
      live = false;
    };
  }, [teamId, version, near]);
  return { pages, state };
}
