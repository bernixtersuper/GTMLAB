import { API_URL, getSession } from "@/lib/api";

/**
 * A team's published deck, rendered in the browser. `pdfjs-dist` is imported only when a deck is
 * first needed. The endpoint needs the bearer token, so the PDF is fetched as a blob (never an
 * `<iframe src>`). Pages are rendered one at a time, at the width asked for, and cached.
 */

const MAX_PAGES = 60;

export class DeckError extends Error {}

export async function deckBlob(teamId: string): Promise<Blob> {
  const res = await fetch(`${API_URL}/gallery/teams/${encodeURIComponent(teamId)}/deck`, {
    headers: { Authorization: `Bearer ${getSession()?.token}` },
  });
  if (!res.ok) throw new DeckError("No se pudo abrir el deck.");
  return res.blob();
}

export type Deck = {
  numPages: number;
  /** Object URL of page `n` (1-based) as a JPEG about `width` px wide. */
  page: (n: number, width: number) => Promise<string>;
};

const decks = new Map<string, Promise<Deck>>();

async function open(teamId: string): Promise<Deck> {
  const blob = await deckBlob(teamId);
  const pdfjs = await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();
  const pdf = await pdfjs.getDocument({ data: await blob.arrayBuffer() }).promise;
  const done = new Map<string, Promise<string>>();
  return {
    numPages: Math.min(pdf.numPages, MAX_PAGES),
    page(n, width) {
      const key = `${n}@${width}`;
      let p = done.get(key);
      if (!p) {
        p = (async () => {
          const page = await pdf.getPage(n);
          const base = page.getViewport({ scale: 1 });
          const viewport = page.getViewport({ scale: width / base.width });
          const canvas = document.createElement("canvas");
          canvas.width = Math.floor(viewport.width);
          canvas.height = Math.floor(viewport.height);
          await page.render({ canvas, viewport }).promise;
          page.cleanup();
          const out = await new Promise<Blob | null>((ok) => canvas.toBlob(ok, "image/jpeg", 0.88));
          if (!out) throw new DeckError("No se pudo mostrar la página.");
          return URL.createObjectURL(out);
        })();
        p.catch(() => done.delete(key));
        done.set(key, p);
      }
      return p;
    },
  };
}

/** Cached per team and deck version (the pitch's `created_at`), so reopening a pitch costs nothing. */
export function getDeck(teamId: string, version: string): Promise<Deck> {
  const key = `${teamId}:${version}`;
  let p = decks.get(key);
  if (!p) {
    p = open(teamId);
    decks.set(key, p);
    p.catch(() => decks.delete(key));
  }
  return p;
}
