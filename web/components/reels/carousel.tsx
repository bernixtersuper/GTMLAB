"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { loadDeck } from "@/components/reels/deck";
import { cn } from "@/lib/utils";

/** The slides of one item: the video first, then the deck pages, like a multi-photo post. */
export function Carousel({ slides, labels }: { slides: React.ReactNode[]; labels: string[] }) {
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
      className="relative size-full"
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
      <div ref={track} className="reels-track flex size-full overflow-x-auto">
        {slides.map((s, n) => (
          <div key={n} className="size-full shrink-0 snap-center" role={many ? "group" : undefined} aria-roledescription={many ? "diapositiva" : undefined} aria-label={many ? `${n + 1} de ${slides.length}: ${labels[n]}` : undefined}>
            {s}
          </div>
        ))}
      </div>
      {many && (
        <>
          <div className="pointer-events-none absolute inset-x-0 top-2.5 z-10 flex justify-center">
            <div className="flex items-center gap-1.5 rounded-full bg-black/55 px-2.5 py-1.5 backdrop-blur" aria-hidden>
              {slides.map((_, n) => (
                <span key={n} className={cn("h-1.5 rounded-full transition-all", n === i ? "w-4 bg-white" : "w-1.5 bg-white/40")} />
              ))}
            </div>
          </div>
          {i > 0 && (
            <button type="button" onClick={() => go(i - 1)} aria-label="Anterior" className="absolute top-1/2 left-1.5 z-10 grid size-9 -translate-y-1/2 place-items-center rounded-full bg-black/60 text-white backdrop-blur hover:bg-black/80">
              <ChevronLeft className="size-5" aria-hidden />
            </button>
          )}
          {i < slides.length - 1 && (
            <button type="button" onClick={() => go(i + 1)} aria-label="Siguiente" className="absolute top-1/2 right-1.5 z-10 grid size-9 -translate-y-1/2 place-items-center rounded-full bg-black/60 text-white backdrop-blur hover:bg-black/80">
              <ChevronRight className="size-5" aria-hidden />
            </button>
          )}
        </>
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
