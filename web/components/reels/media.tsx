"use client";

import { ExternalLink, Play } from "lucide-react";
import { useEffect, useState } from "react";
import { getDeck } from "@/components/reels/deck";
import { Button } from "@/components/ui/button";
import type { Media } from "@/lib/media";
import { cn } from "@/lib/utils";

/**
 * Media of a feed card (spec 006 FR-06): a poster until the viewer taps, and only then the iframe.
 * Nothing autoplays. The poster is a plain `<img>` the browser loads from YouTube; the server never
 * fetches. Fills its parent, which sets the aspect ratio.
 */

/** Locked down: the embed can run its own scripts and open its own links, nothing else. */
const SANDBOX = "allow-scripts allow-same-origin allow-presentation allow-popups allow-popups-to-escape-sandbox allow-forms";

export function EmbedFrame({ media, title, autoFocus = false }: { media: Media; title: string; autoFocus?: boolean }) {
  const [on, setOn] = useState(false);
  if (on && media.embed)
    return (
      <iframe
        src={media.embed}
        title={title}
        allow="fullscreen; picture-in-picture; encrypted-media"
        allowFullScreen
        sandbox={SANDBOX}
        referrerPolicy="strict-origin-when-cross-origin"
        className="size-full border-0 bg-muted"
      />
    );
  return (
    // the whole poster is clickable; the labelled button inside is what keyboards and screen readers use
    <div className="relative flex size-full cursor-pointer flex-col items-center justify-center gap-2 bg-muted" onClick={() => setOn(true)}>
      {media.poster ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={media.poster} alt="" className="absolute inset-0 size-full object-cover" referrerPolicy="no-referrer" loading="lazy" />
      ) : null}
      <Button type="button" variant="secondary" size="icon-lg" className="relative rounded-full border-border" aria-label={`Reproducir: ${title}`} autoFocus={autoFocus}>
        <Play className="size-5 fill-current" aria-hidden />
      </Button>
      {!media.poster && <span className="relative text-sm text-muted-foreground">{media.label}</span>}
    </div>
  );
}

/** Links we cannot embed (LinkedIn, unknown hosts, short links): a card with the host and an open button. */
export function LinkCard({ media, url }: { media: Media | null; url: string }) {
  const open = media?.openUrl;
  const name = media?.label === "Link" || !media ? (media?.host ?? url) : media.label;
  return (
    <div className="flex size-full min-h-52 flex-col items-center justify-center gap-3 bg-muted p-6 text-center">
      <p className="text-sm text-muted-foreground">{media?.label ?? "Link"}</p>
      <p className="max-w-full truncate text-lg font-medium">{media?.host ?? url}</p>
      {open ? (
        <Button variant="outline" asChild>
          <a href={open} target="_blank" rel="noopener noreferrer">
            Abrir en {name} <ExternalLink aria-hidden />
            <span className="sr-only">(se abre en otra pestaña)</span>
          </a>
        </Button>
      ) : (
        <p className="text-sm text-muted-foreground">El link no es seguro (no empieza con https://).</p>
      )}
    </div>
  );
}

export const frameClass = (media: Media | null) => cn(media?.embed ? (media.tall ? "aspect-[4/5]" : "aspect-video") : "");

/**
 * What a pitch card shows before it is opened: the video poster, or the first deck page, with a play
 * button. Nothing loads from a third party but the YouTube thumbnail. Clicking anywhere opens the viewer.
 */
export function PitchCover({ media, teamId, version, hasDeck, near, onOpen }: { media: Media | null; teamId: string; version: string; hasDeck: boolean; near: boolean; onOpen: () => void }) {
  const [first, setFirst] = useState<string | null>(null);
  useEffect(() => {
    if (!hasDeck || media?.poster || !near) return;
    let live = true;
    getDeck(teamId, version)
      .then((d) => d.page(1, 720))
      .then((u) => live && setFirst(u), () => undefined);
    return () => {
      live = false;
    };
  }, [hasDeck, media?.poster, near, teamId, version]);
  const image = media?.poster ?? first;
  const parts = [media ? "Video" : null, hasDeck ? "Deck" : null].filter(Boolean).join(" + ");
  return (
    <div className="relative grid aspect-video w-full cursor-pointer place-items-center bg-muted" onClick={onOpen}>
      {image && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={image} alt="" className={cn("absolute inset-0 size-full", media?.poster ? "object-cover" : "object-contain")} referrerPolicy="no-referrer" loading="lazy" />
      )}
      {!image && <span className="absolute bottom-3 left-3 text-sm text-muted-foreground">{media?.label ?? "Deck"}</span>}
      <span className="relative grid size-12 place-items-center rounded-full border bg-background/80 text-foreground" aria-hidden>
        <Play className="size-5 fill-current" />
      </span>
      {parts && <span className="absolute right-2 bottom-2 rounded-full border bg-background/90 px-2 py-0.5 text-sm text-muted-foreground">{parts}</span>}
    </div>
  );
}
