"use client";

import { ExternalLink, Play } from "lucide-react";
import { useState } from "react";
import type { Media } from "@/lib/media";
import { cn } from "@/lib/utils";

/**
 * Media of a reel (spec 006 FR-06): a poster until the viewer taps, and only then the iframe. Nothing
 * autoplays. The poster is a plain `<img>` the browser loads from YouTube; the server never fetches.
 */

const GRADIENT: Record<string, string> = {
  youtube: "from-red-950 via-zinc-950 to-zinc-900",
  vimeo: "from-cyan-950 via-zinc-950 to-zinc-900",
  instagram: "from-fuchsia-950 via-purple-950 to-orange-950",
  tiktok: "from-cyan-950 via-zinc-950 to-pink-950",
  linkedin: "from-sky-950 via-zinc-950 to-zinc-900",
  other: "from-violet-950 via-zinc-950 to-zinc-900",
};

/** Locked down: the embed can run its own scripts and open its own links, nothing else. */
const SANDBOX = "allow-scripts allow-same-origin allow-presentation allow-popups allow-popups-to-escape-sandbox allow-forms";

export function EmbedFrame({ media, title }: { media: Media; title: string }) {
  const [on, setOn] = useState(false);
  const wide = !media.tall;
  return (
    <div className="relative grid size-full place-items-center overflow-hidden bg-black">
      {/* blurred backdrop so a 16:9 video in a tall card does not look like a hole */}
      {media.poster ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={media.poster} alt="" aria-hidden className="absolute inset-0 size-full scale-125 object-cover opacity-40 blur-2xl" referrerPolicy="no-referrer" loading="lazy" />
      ) : (
        <div className={cn("absolute inset-0 bg-gradient-to-br", GRADIENT[media.platform])} aria-hidden />
      )}
      <div className={cn("relative overflow-hidden bg-zinc-950", wide ? "aspect-video w-full" : "size-full")}>
        {on && media.embed ? (
          <iframe
            src={media.embed}
            title={title}
            allow="fullscreen; picture-in-picture; encrypted-media"
            allowFullScreen
            sandbox={SANDBOX}
            referrerPolicy="strict-origin-when-cross-origin"
            className="absolute inset-0 size-full border-0"
          />
        ) : (
          <button
            type="button"
            onClick={() => setOn(true)}
            aria-label={`Reproducir: ${title}`}
            className="group absolute inset-0 grid size-full place-items-center focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-white"
          >
            {media.poster ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={media.poster} alt="" className={cn("absolute inset-0 size-full", wide ? "object-cover" : "object-contain")} referrerPolicy="no-referrer" loading="lazy" />
            ) : (
              <span className={cn("absolute inset-0 bg-gradient-to-br", GRADIENT[media.platform])} aria-hidden>
                <span className="absolute inset-0 bg-[repeating-linear-gradient(0deg,transparent_0_3px,rgb(255_255_255/0.035)_3px_4px)]" />
              </span>
            )}
            {!media.poster && <span className="absolute top-[18%] text-sm font-semibold tracking-[0.3em] text-white/70 uppercase">{media.label}</span>}
            <span className="relative grid size-16 place-items-center rounded-full border border-white/40 bg-black/55 text-white shadow-[0_0_24px_rgb(255_43_214/0.55)] backdrop-blur transition-transform group-hover:scale-110 group-active:scale-95">
              <Play className="size-7 translate-x-0.5 fill-current" aria-hidden />
            </span>
          </button>
        )}
      </div>
    </div>
  );
}

/** Links we cannot embed (LinkedIn, unknown hosts, short links): a card, not a plain row. */
export function LinkCard({ media, url, caption }: { media: Media | null; url: string; caption?: string }) {
  const platform = media?.platform ?? "other";
  const open = media?.openUrl;
  return (
    <div className={cn("relative grid size-full place-items-center overflow-hidden bg-gradient-to-br p-6", GRADIENT[platform])}>
      <div className="pointer-events-none absolute inset-0 bg-[repeating-linear-gradient(0deg,transparent_0_3px,rgb(255_255_255/0.03)_3px_4px)]" aria-hidden />
      <div className="relative flex w-full max-w-xs flex-col items-center gap-4 rounded-2xl border border-white/15 bg-black/40 p-6 text-center backdrop-blur">
        <span className="rounded-md border border-white/30 px-2 py-0.5 text-xs font-semibold tracking-[0.25em] text-white/80 uppercase">{media?.label ?? "Link"}</span>
        <p className="max-w-full truncate text-lg font-medium">{media?.host ?? url}</p>
        {caption && <p className="line-clamp-4 text-sm break-words text-white/75">{caption}</p>}
        {open ? (
          <a
            href={open}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex h-11 items-center gap-2 rounded-full bg-white px-5 font-medium text-black transition-transform hover:scale-105 active:scale-95"
          >
            Abrir en {media?.label === "Link" ? media.host : media?.label} <ExternalLink className="size-4" aria-hidden />
            <span className="sr-only">(se abre en otra pestaña)</span>
          </a>
        ) : (
          <p className="text-sm text-white/60">El link no es seguro (no empieza con https://).</p>
        )}
      </div>
    </div>
  );
}
