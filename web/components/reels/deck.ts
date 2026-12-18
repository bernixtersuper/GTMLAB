import { API_URL, getSession } from "@/lib/api";

/**
 * Renders a team's published deck to page images in the browser. `pdfjs-dist` is imported only when
 * a card with a deck is near the viewport. The endpoint needs the bearer token, so the PDF is fetched
 * as a blob (never an `<iframe src>`), and the pages become object URLs.
 */

const MAX_PAGES = 30;
const WIDTH = 900;

export class DeckError extends Error {}

const cache = new Map<string, Promise<string[]>>();

export async function deckBlob(teamId: string): Promise<Blob> {
  const res = await fetch(`${API_URL}/gallery/teams/${encodeURIComponent(teamId)}/deck`, {
    headers: { Authorization: `Bearer ${getSession()?.token}` },
  });
  if (!res.ok) throw new DeckError("No se pudo abrir el deck.");
  return res.blob();
}

async function render(teamId: string, onPage: (urls: string[]) => void): Promise<string[]> {
  const blob = await deckBlob(teamId);
  const pdfjs = await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();
  const pdf = await pdfjs.getDocument({ data: await blob.arrayBuffer() }).promise;
  const urls: string[] = [];
  const n = Math.min(pdf.numPages, MAX_PAGES);
  for (let i = 1; i <= n; i++) {
    const page = await pdf.getPage(i);
    const base = page.getViewport({ scale: 1 });
    const viewport = page.getViewport({ scale: WIDTH / base.width });
    const canvas = document.createElement("canvas");
    canvas.width = Math.floor(viewport.width);
    canvas.height = Math.floor(viewport.height);
    await page.render({ canvas, viewport }).promise;
    const out = await new Promise<Blob | null>((ok) => canvas.toBlob(ok, "image/jpeg", 0.85));
    page.cleanup();
    if (out) urls.push(URL.createObjectURL(out));
    onPage([...urls]);
  }
  return urls;
}

/** Pages already rendered stay cached per team and deck version, so a reload of the feed costs nothing. */
export function loadDeck(teamId: string, version: string, onPage: (urls: string[]) => void): Promise<string[]> {
  const key = `${teamId}:${version}`;
  let p = cache.get(key);
  if (!p) {
    p = render(teamId, onPage);
    cache.set(key, p);
    p.catch(() => cache.delete(key));
  } else {
    p.then(onPage, () => undefined);
  }
  return p;
}
