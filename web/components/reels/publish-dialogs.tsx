"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { Field, Pill } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, post } from "@/lib/api";
import type { FeedPost, MyPitch, PostKind } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Same rule as the server: https only, no spaces. */
const HTTPS = /^https:\/\/[^\s/?#]+\S*$/;
const CAPTION_MAX = 280;
const KINDS: PostKind[] = ["reel", "video", "post"];
export const POST_KIND_ES: Record<string, string> = { reel: "Reel", video: "Video", post: "Post" };

/** Spec 003 FR-08: the Social composer, now behind a "Publicar" button. Same fields and checks as before. */
function PostForm({ onDone }: { onDone: () => void }) {
  const [kind, setKind] = useState<PostKind>("reel");
  const [url, setUrl] = useState("");
  const [caption, setCaption] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const urlOk = HTTPS.test(url.trim());

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!urlOk) return;
    setBusy(true);
    setError(null);
    try {
      await post<FeedPost>("/posts", { kind, url: url.trim(), caption: caption.trim() });
      toast.success("Publicado. Ya lo ven todos los equipos.");
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No pudimos publicar.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <fieldset>
        <legend className="mb-1.5 font-medium">Qué publicás</legend>
        <div className="flex gap-2">
          {KINDS.map((k) => (
            <button
              key={k}
              type="button"
              aria-pressed={kind === k}
              onClick={() => setKind(k)}
              className={cn(
                "h-9 rounded-full border px-4 text-sm font-medium transition-colors",
                kind === k ? "border-section bg-surface-2 text-foreground" : "bg-surface text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              {POST_KIND_ES[k]}
            </button>
          ))}
        </div>
      </fieldset>
      <Field label="Link" htmlFor="post-url" hint={url && !urlOk ? "Tiene que ser un link que empiece con https://" : "De Instagram, TikTok, YouTube o donde lo hayas subido."}>
        <Input id="post-url" type="url" inputMode="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://" maxLength={500} aria-invalid={url.length > 0 && !urlOk} autoFocus />
      </Field>
      <div className="space-y-1.5">
        <div className="flex items-baseline justify-between gap-3">
          <label htmlFor="post-caption" className="font-medium">
            Texto
          </label>
          <span className={cn("num text-sm", caption.length >= CAPTION_MAX ? "text-warning" : "text-faint")} aria-live="polite">
            {caption.length}/{CAPTION_MAX}
          </span>
        </div>
        <Textarea id="post-caption" value={caption} onChange={(e) => setCaption(e.target.value.slice(0, CAPTION_MAX))} maxLength={CAPTION_MAX} rows={3} placeholder="Contá en una línea de qué se trata." />
      </div>
      {error && (
        <p className="text-danger" role="alert">
          {error}
        </p>
      )}
      <div className="flex justify-end gap-2 pt-1">
        <Button type="button" variant="cancel" onClick={onDone} disabled={busy}>
          Cancelar
        </Button>
        <Button type="submit" variant="confirm" disabled={!urlOk || busy}>
          {busy ? "Publicando…" : "Publicar"}
        </Button>
      </div>
    </form>
  );
}

export function PostDialog({ open, onOpenChange, onPosted }: { open: boolean; onOpenChange: (o: boolean) => void; onPosted: () => void }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="gap-4 border bg-surface p-6 sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="text-xl font-semibold">Publicar en Social</DialogTitle>
          <DialogDescription className="text-base">Lo ven todos los equipos. Las reacciones son para darse aliento: no suman puntos.</DialogDescription>
        </DialogHeader>
        <PostForm
          onDone={() => {
            onOpenChange(false);
            onPosted();
          }}
        />
      </DialogContent>
    </Dialog>
  );
}

/** Spec 006 FR-04: the team chooses what goes to the gallery. The deck itself is uploaded from the demo page. */
function PitchForm({ p, onDone, onSaved }: { p: MyPitch; onDone: () => void; onSaved: () => void }) {
  const [line, setLine] = useState(p.pitch_line);
  const [video, setVideo] = useState(p.video_url ?? "");
  const [busy, setBusy] = useState(false);
  const videoOk = video.trim() === "" || HTTPS.test(video.trim());
  const canPublish = (p.has_deck || video.trim() !== "") && videoOk && !busy;

  async function run(fn: () => Promise<unknown>, ok: string) {
    setBusy(true);
    try {
      await fn();
      toast.success(ok);
      onSaved();
      onDone();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar.");
      setBusy(false);
    }
  }

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (canPublish) void run(() => post("/gallery/pitch", { pitch_line: line.trim(), video_url: video.trim() || null }), p.published ? "Actualizaste tu pitch." : "Listo, tu pitch queda en la galería.");
      }}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Pill tone={p.published ? "success" : "neutral"}>{p.published ? "Publicado" : "Sin publicar"}</Pill>
        <Pill tone={p.has_deck ? "success" : "neutral"}>{p.has_deck ? "Deck subido" : "Sin deck"}</Pill>
      </div>
      <p className="text-muted-foreground">
        {p.has_deck ? "Se publica el deck que tenés subido ahora, después del video." : "Todavía no subiste un deck: podés publicar solo un video."}{" "}
        <Link href="/equipo/demo" className="text-foreground underline underline-offset-4">
          {p.has_deck ? "Cambiar el deck" : "Subir un deck"}
        </Link>
      </p>
      <Field label="Tu pitch en una línea" htmlFor="g-line" hint={`${line.length}/140`}>
        <Input id="g-line" value={line} maxLength={140} onChange={(e) => setLine(e.target.value)} placeholder="Qué hacés y para quién" autoFocus />
      </Field>
      <Field label="Link del video (opcional)" htmlFor="g-video" hint={!videoOk ? "Tiene que ser un link que empiece con https://" : "YouTube, Vimeo, Instagram, TikTok o donde lo hayas subido."}>
        <Input id="g-video" type="url" inputMode="url" value={video} onChange={(e) => setVideo(e.target.value)} placeholder="https://" maxLength={500} aria-invalid={!videoOk} />
      </Field>
      <div className="flex flex-wrap justify-end gap-2 pt-1">
        {p.published && (
          <Button type="button" variant="outline" disabled={busy} className="mr-auto" onClick={() => run(() => api("/gallery/pitch", { method: "DELETE" }), "Sacaste tu pitch de la galería.")}>
            Dejar de publicar
          </Button>
        )}
        <Button type="button" variant="cancel" onClick={onDone} disabled={busy}>
          Cancelar
        </Button>
        <Button type="submit" variant="confirm" disabled={!canPublish}>
          {busy ? "Guardando…" : p.published ? "Actualizar" : "Publicar en la galería"}
        </Button>
      </div>
    </form>
  );
}

export function PitchDialog({ open, onOpenChange, pitch, onSaved }: { open: boolean; onOpenChange: (o: boolean) => void; pitch: MyPitch | null; onSaved: () => void }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="gap-4 border bg-surface p-6 sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="text-xl font-semibold">{pitch?.published ? "Editar mi pitch" : "Publicar mi pitch"}</DialogTitle>
          <DialogDescription className="text-base">Lo ven todos los equipos cuando la organización abre la galería. Lo que no publicás no se muestra.</DialogDescription>
        </DialogHeader>
        {pitch ? <PitchForm p={pitch} onDone={() => onOpenChange(false)} onSaved={onSaved} /> : <p className="py-6 text-center text-muted-foreground">Cargando…</p>}
      </DialogContent>
    </Dialog>
  );
}
