"use client";

import { ExternalLink, FileText } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { ReactionIcon } from "@/components/gallery-icons";
import { Empty, Failed, Loading, Panel } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Dialog, DialogConfirmFooter, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, API_URL, getSession, post, useApi } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { Gallery, GalleryItem, GalleryStatus, GalleryTeam, Vertical } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Spec 006: the gallery, shared by teams (`/equipo/galeria`) and staff (`/galeria`). Videos never
 * autoplay and only load when scrolled near (FR-06); other links open outside the app.
 */

const KIND_ES: Record<string, string> = { pitch: "Pitch", reel: "Reel", video: "Video", post: "Post" };

/** YouTube and Vimeo links embed; anything else stays a link. Never autoplay. */
export function embedUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const u = new URL(url);
    const h = u.hostname.replace(/^www\./, "");
    let id: string | null = null;
    if (h === "youtu.be") id = u.pathname.slice(1);
    else if (h === "youtube.com" || h === "m.youtube.com")
      id = u.searchParams.get("v") ?? /^\/(?:shorts|embed)\/([\w-]+)/.exec(u.pathname)?.[1] ?? null;
    if (id && /^[\w-]{6,20}$/.test(id)) return `https://www.youtube-nocookie.com/embed/${id}`;
    const vimeo = h === "vimeo.com" ? /^\/(\d+)/.exec(u.pathname)?.[1] : null;
    if (vimeo) return `https://player.vimeo.com/video/${vimeo}`;
  } catch {
    /* not a URL: no embed */
  }
  return null;
}

function host(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

function LinkCard({ url, label }: { url: string; label: string }) {
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="flex min-w-0 items-center gap-2.5 rounded-lg border bg-surface-2 px-3 py-2.5 transition-colors hover:border-input"
    >
      <span className="shrink-0 rounded-md border px-1.5 text-sm font-medium">{label}</span>
      <span className="min-w-0 flex-1 truncate text-sm text-muted-foreground">{host(url)}</span>
      <ExternalLink className="size-4 shrink-0 text-muted-foreground" aria-hidden />
      <span className="sr-only">(se abre en otra pestaña)</span>
    </a>
  );
}

function Video({ url, label }: { url: string; label: string }) {
  const src = embedUrl(url);
  if (!src) return <LinkCard url={url} label={label} />;
  return (
    <div className="space-y-2">
      <div className="aspect-video overflow-hidden rounded-lg border bg-surface-2">
        <iframe
          src={src}
          title={`${label} de la galería`}
          loading="lazy"
          allow="fullscreen; picture-in-picture"
          referrerPolicy="strict-origin-when-cross-origin"
          className="size-full"
        />
      </div>
      <a href={url} target="_blank" rel="noopener noreferrer" className="text-sm text-muted-foreground underline-offset-4 hover:underline">
        Abrir en {host(url)}
      </a>
    </div>
  );
}

async function openDeck(teamId: string) {
  // The deck needs the bearer token, so fetch it and open a blob URL
  const res = await fetch(`${API_URL}/gallery/teams/${encodeURIComponent(teamId)}/deck`, {
    headers: { Authorization: `Bearer ${getSession()?.token}` },
  });
  if (!res.ok) return toast.error("No se pudo abrir el deck.");
  window.open(URL.createObjectURL(await res.blob()), "_blank", "noopener");
}

function Reactions({
  item,
  all,
  readOnly,
  busy,
  onToggle,
}: {
  item: GalleryItem;
  all: Gallery["reactions"];
  readOnly: boolean;
  busy: string | null;
  onToggle: (id: string, on: boolean) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label="Reacciones">
      {all.map((r) => {
        const n = item.reactions[r.id] ?? 0;
        const on = item.mine.includes(r.id);
        if (readOnly && n === 0) return null;
        return (
          <button
            key={r.id}
            type="button"
            aria-pressed={on}
            disabled={readOnly || busy === r.id}
            onClick={() => onToggle(r.id, !on)}
            title={r.label_es}
            className={cn(
              "flex h-9 items-center gap-1.5 rounded-full border px-2.5 text-sm transition-colors disabled:opacity-60",
              on ? "border-primary bg-primary-soft text-primary" : "bg-surface text-muted-foreground",
              !readOnly && !on && "hover:bg-muted hover:text-foreground",
            )}
          >
            <ReactionIcon id={r.id} on={on} />
            <span className="sr-only">{r.label_es}:</span>
            <span className="num">{n}</span>
          </button>
        );
      })}
    </div>
  );
}

function ItemCard({
  team,
  item,
  all,
  own,
  onToggle,
  busy,
}: {
  team: GalleryTeam;
  item: GalleryItem;
  all: Gallery["reactions"];
  own: boolean;
  busy: string | null;
  onToggle: (id: string, on: boolean) => void;
}) {
  const label = KIND_ES[item.kind] ?? item.kind;
  return (
    <article className="space-y-3 rounded-xl border bg-surface p-4">
      <header className="flex items-center gap-2">
        <span className="rounded-md border px-1.5 text-sm font-medium">{label}</span>
        <span className="num ml-auto text-sm text-faint">{dateTime(item.created_at)}</span>
      </header>
      {item.kind === "pitch" ? (
        <div className="space-y-3">
          {item.video_url && <Video url={item.video_url} label="Video del pitch" />}
          {item.has_deck && (
            <Button variant="outline" onClick={() => openDeck(team.team.id)}>
              <FileText /> Ver el deck
            </Button>
          )}
        </div>
      ) : (
        <>
          {item.caption && <p className="break-words whitespace-pre-line">{item.caption}</p>}
          {item.url && <Video url={item.url} label={label} />}
        </>
      )}
      {own && <p className="text-sm text-muted-foreground">Es de tu equipo: acá solo ves las reacciones.</p>}
      <Reactions item={item} all={all} readOnly={own} busy={busy} onToggle={onToggle} />
    </article>
  );
}

function OpenSwitch({ open, onChanged }: { open: boolean; onChanged: () => void }) {
  const [ask, setAsk] = useState(false);
  const [busy, setBusy] = useState(false);
  async function flip() {
    setBusy(true);
    try {
      await post("/organizer/gallery", { open: !open });
      toast.success(open ? "Cerraste la galería para los equipos." : "Abriste la galería para todos.");
      setAsk(false);
      onChanged();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo cambiar.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Panel className="flex flex-wrap items-center gap-4">
      <div className="min-w-0 flex-1">
        <p className="font-medium">{open ? "La galería está abierta" : "La galería está cerrada para los equipos"}</p>
        <p className="text-muted-foreground">
          {open
            ? "Todos los equipos ven lo que se publicó y pueden reaccionar."
            : "Los equipos no la ven durante la noche, para que no se copien. Jurado y staff sí."}
        </p>
      </div>
      <Button variant={open ? "outline" : "default"} onClick={() => setAsk(true)}>
        {open ? "Cerrar galería" : "Abrir galería"}
      </Button>
      <Dialog open={ask} onOpenChange={(o) => !o && !busy && setAsk(false)}>
        <DialogContent className="gap-5 border bg-surface p-6 sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="text-xl font-semibold">{open ? "¿Cerrás la galería?" : "¿Abrís la galería?"}</DialogTitle>
            <DialogDescription className="text-base">
              {open ? "Los equipos dejan de verla enseguida." : "Todos los equipos pasan a ver los pitches y los videos de los demás."}
            </DialogDescription>
          </DialogHeader>
          <DialogConfirmFooter
            className="-mx-6 -mb-6 bg-transparent px-6 pb-6"
            onCancel={() => setAsk(false)}
            onConfirm={flip}
            cancelDisabled={busy}
            confirmDisabled={busy}
            confirmLabel={busy ? "Guardando…" : open ? "Cerrar" : "Abrir"}
          />
        </DialogContent>
      </Dialog>
    </Panel>
  );
}

export function GalleryView({ canSwitch = false }: { canSwitch?: boolean }) {
  const status = useApi<GalleryStatus>("/gallery/status");
  const canView = status.data?.can_view ?? false;
  const gallery = useApi<Gallery>(canView ? "/gallery" : null);
  const verticals = useApi<{ verticals: Vertical[] }>("/verticals");
  const [busy, setBusy] = useState<{ key: string; reaction: string } | null>(null);
  const { reload } = gallery;

  async function toggle(key: string, reaction: string, on: boolean) {
    setBusy({ key, reaction });
    try {
      const path = `/gallery/items/${encodeURIComponent(key)}/reactions`;
      if (on) await post(path, { reaction });
      else await api(`${path}/${encodeURIComponent(reaction)}`, { method: "DELETE" });
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No pudimos guardar la reacción.");
    } finally {
      setBusy(null);
    }
  }

  const g = gallery.data;
  const vertical = (id: string | null) => verticals.data?.verticals.find((v) => v.id === id) ?? null;
  return (
    <div className="space-y-8">
      <div className="max-w-3xl">
        <h1 className="text-3xl">Galería</h1>
        <p className="mt-2 text-muted-foreground">
          Lo que los equipos publicaron: sus pitches, reels y videos. Reaccioná a lo que más te gustó. Las reacciones son
          para darse aliento: no suman puntos ni arman ningún ranking.
        </p>
      </div>
      {canSwitch && status.data && <OpenSwitch open={status.data.open} onChanged={status.reload} />}
      {status.error ? (
        <Failed message={status.error} retry={status.reload} />
      ) : !status.data ? (
        <Loading />
      ) : !status.data.can_view ? (
        <Empty title="La galería todavía no está abierta">La abren al final de la noche. Ahí vas a poder ver lo que publicaron todos los equipos.</Empty>
      ) : gallery.error ? (
        <Failed message={gallery.error} retry={reload} />
      ) : !g ? (
        <Loading />
      ) : g.teams.length === 0 ? (
        <Empty title="Todavía no hay nada publicado">Cuando un equipo publique su pitch o un video, aparece acá.</Empty>
      ) : (
        <div className="space-y-10">
          {g.teams.map((t) => {
            const v = vertical(t.team.vertical);
            const own = t.team.id === g.own_team_id;
            return (
              <section key={t.team.id} className="space-y-3" aria-labelledby={`g-${t.team.id}`}>
                <div>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <h2 id={`g-${t.team.id}`} className="text-xl">
                      {t.team.name}
                    </h2>
                    {v && (
                      <span className="flex h-6 items-center gap-1.5 rounded-full border px-2 text-sm text-muted-foreground">
                        <span className="size-1.5 rounded-full" style={{ background: v.accent }} aria-hidden />
                        {v.name_es}
                      </span>
                    )}
                    {own && <span className="text-sm text-muted-foreground">Tu equipo</span>}
                  </div>
                  {t.pitch_line && <p className="mt-1 text-muted-foreground">{t.pitch_line}</p>}
                </div>
                <div className="grid gap-3 md:grid-cols-2">
                  {t.items.map((it) => (
                    <ItemCard
                      key={it.key}
                      team={t}
                      item={it}
                      all={g.reactions}
                      own={own}
                      busy={busy?.key === it.key ? busy.reaction : null}
                      onToggle={(r, on) => toggle(it.key, r, on)}
                    />
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
