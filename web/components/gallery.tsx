"use client";

import { useMemo, useState } from "react";
import { toast } from "sonner";
import { Empty, Failed, Panel } from "@/components/kit";
import { PublishButton, ReelsFeed, ReelsSkeleton, type ReelItem } from "@/components/reels/feed";
import { PitchDialog } from "@/components/reels/publish-dialogs";
import { Button } from "@/components/ui/button";
import { Dialog, DialogConfirmFooter, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, post, useApi } from "@/lib/api";
import type { Gallery, GalleryStatus, MyPitch, Vertical } from "@/lib/types";

/**
 * Spec 006: the gallery, shared by teams (`/equipo/galeria`) and staff (`/galeria`), as a reels feed:
 * one card per item. Videos never autoplay and only load on tap (FR-06). A pitch with a video and a
 * deck is one carousel: the video first, then the deck pages.
 */

const KIND_ES: Record<string, string> = { pitch: "Pitch", reel: "Reel", video: "Video", post: "Post" };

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

export function GalleryView({ canSwitch = false, canPublish = false }: { canSwitch?: boolean; canPublish?: boolean }) {
  const status = useApi<GalleryStatus>("/gallery/status");
  const canView = status.data?.can_view ?? false;
  const gallery = useApi<Gallery>(canView ? "/gallery" : null);
  const verticals = useApi<{ verticals: Vertical[] }>("/verticals");
  const mine = useApi<MyPitch>(canPublish ? "/gallery/pitch" : null);
  const [busy, setBusy] = useState<{ key: string; id: string } | null>(null);
  const [editing, setEditing] = useState(false);
  const { reload } = gallery;

  async function toggle(it: ReelItem, reaction: string, on: boolean) {
    setBusy({ key: it.key, id: reaction });
    try {
      const path = `/gallery/items/${encodeURIComponent(it.key)}/reactions`;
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
  const items = useMemo<ReelItem[]>(() => {
    if (!g) return [];
    return g.teams.flatMap((t) => {
      const v = verticals.data?.verticals.find((x) => x.id === t.team.vertical) ?? null;
      const own = t.team.id === g.own_team_id;
      return t.items.map((it) => ({
        key: it.key,
        team: { id: t.team.id, name: t.team.name },
        vertical: v,
        kind: KIND_ES[it.kind] ?? it.kind,
        own,
        caption: it.kind === "pitch" ? t.pitch_line : (it.caption ?? ""),
        url: it.kind === "pitch" ? (it.video_url ?? null) : (it.url ?? null),
        hasDeck: it.kind === "pitch" && Boolean(it.has_deck),
        createdAt: it.created_at,
        reactions: it.reactions,
        mine: it.mine,
      }));
    });
  }, [g, verticals.data]);
  const reactions = useMemo(() => (g?.reactions ?? []).map((r) => ({ id: r.id, label: r.label_es })), [g]);

  const publishLabel = mine.data?.published ? "Editar mi pitch" : "Publicar mi pitch";
  const open = () => setEditing(true);
  return (
    <div className="space-y-5 lg:space-y-6">
      <div className="hidden items-start gap-4 sm:flex">
        <div className="max-w-3xl flex-1">
          <h1 className="text-3xl">Galería</h1>
          <p className="mt-2 text-muted-foreground">
            Lo que los equipos publicaron: sus pitches, reels y videos. Reaccioná a lo que más te gustó. Las reacciones son para darse aliento: no suman puntos ni arman ningún ranking.
          </p>
        </div>
        {canPublish && (
          <div className="ml-auto">
            <PublishButton label={publishLabel} onClick={open} />
          </div>
        )}
      </div>
      <h1 className="sr-only sm:hidden">Galería</h1>
      {canSwitch && status.data && <OpenSwitch open={status.data.open} onChanged={status.reload} />}
      {status.error ? (
        <Failed message={status.error} retry={status.reload} />
      ) : !status.data ? (
        <ReelsSkeleton />
      ) : !status.data.can_view ? (
        <Empty title="La galería todavía no está abierta">La abren al final de la noche. Ahí vas a poder ver lo que publicaron todos los equipos.</Empty>
      ) : gallery.error ? (
        <Failed message={gallery.error} retry={reload} />
      ) : !g ? (
        <ReelsSkeleton />
      ) : items.length === 0 ? (
        <div className="mx-auto max-w-[460px] rounded-2xl border border-dashed border-fuchsia-400/40 bg-black px-6 py-14 text-center shadow-[0_0_40px_rgb(155_92_255/0.15)]">
          <p className="text-xl font-medium">Todavía no hay nada publicado</p>
          <p className="mt-2 text-muted-foreground">Cuando un equipo publique su pitch o un video, aparece acá.</p>
          {canPublish && (
            <Button variant="confirm" className="mt-5" onClick={open}>
              {publishLabel}
            </Button>
          )}
        </div>
      ) : (
        <div className="-mb-6 lg:-mb-8">
          <ReelsFeed items={items} reactions={reactions} busy={busy} onToggle={toggle} />
        </div>
      )}
      {canPublish && items.length > 0 && <PublishButton floating label={publishLabel} onClick={open} />}
      {canPublish && (
        <PitchDialog
          open={editing}
          onOpenChange={setEditing}
          pitch={mine.data}
          onSaved={() => {
            mine.reload();
            status.reload();
            reload();
          }}
        />
      )}
    </div>
  );
}
