"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Empty, Failed, Field, Loading, Panel, Section } from "@/components/kit";
import { POST_KIND_ES, PostCard } from "@/components/social-post";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, post, useApi } from "@/lib/api";
import { useTeam } from "@/lib/team";
import type { FeedPost, PostKind, Sticker, Vertical } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Spec 003 FR-08, FR-09, BR-10: the one place every team sees every team. */

const POLL_MS = 10_000; // another team's post shows within 10 s (FR-08, 002/NFR-07)
const CAPTION_MAX = 280;
const KINDS: PostKind[] = ["reel", "video", "post"];
/** Same rule as the server: https only, no spaces. */
const HTTPS = /^https:\/\/[^\s/?#]+\S*$/;

function Composer({ onPosted }: { onPosted: () => void }) {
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
      setUrl("");
      setCaption("");
      toast.success("Publicado. Ya lo ven todos los equipos.");
      onPosted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No pudimos publicar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel>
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
                  kind === k ? "border-primary bg-primary-soft text-primary" : "bg-surface text-muted-foreground hover:bg-muted hover:text-foreground",
                )}
              >
                {POST_KIND_ES[k]}
              </button>
            ))}
          </div>
        </fieldset>
        <Field label="Link" htmlFor="post-url" hint={url && !urlOk ? "Tiene que ser un link que empiece con https://" : "De Instagram, TikTok, YouTube o donde lo hayas subido."}>
          <Input
            id="post-url"
            type="url"
            inputMode="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://"
            maxLength={500}
            aria-invalid={url.length > 0 && !urlOk}
          />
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
          <Textarea
            id="post-caption"
            value={caption}
            onChange={(e) => setCaption(e.target.value.slice(0, CAPTION_MAX))}
            maxLength={CAPTION_MAX}
            rows={3}
            placeholder="Contá en una línea de qué se trata."
          />
        </div>
        {error && (
          <p className="text-danger" role="alert">
            {error}
          </p>
        )}
        <Button type="submit" size="lg" disabled={!urlOk || busy}>
          {busy ? "Publicando…" : "Publicar"}
        </Button>
      </form>
    </Panel>
  );
}

export default function Social() {
  const { session } = useTeam();
  const feed = useApi<FeedPost[]>("/feed");
  const stickers = useApi<Sticker[]>("/stickers");
  const verticals = useApi<{ verticals: Vertical[] }>("/verticals");
  const [busy, setBusy] = useState<{ post: string; sticker: string } | null>(null);
  const [withdraw, setWithdraw] = useState<FeedPost | null>(null);
  const [withdrawing, setWithdrawing] = useState(false);
  const { reload } = feed;

  useEffect(() => {
    const t = setInterval(() => {
      if (document.visibilityState === "visible") reload();
    }, POLL_MS);
    return () => clearInterval(t);
  }, [reload]);

  async function toggle(p: FeedPost, sticker: string, on: boolean) {
    setBusy({ post: p.id, sticker });
    try {
      const path = `/posts/${encodeURIComponent(p.id)}/reactions`;
      if (on) await post(path, { sticker });
      else await api(`${path}/${encodeURIComponent(sticker)}`, { method: "DELETE" });
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No pudimos guardar la reacción.");
    } finally {
      setBusy(null);
    }
  }

  async function confirmWithdraw() {
    if (!withdraw) return;
    setWithdrawing(true);
    try {
      await post(`/posts/${encodeURIComponent(withdraw.id)}/withdraw`, {});
      toast.success("Retiraste el post.");
      setWithdraw(null);
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No pudimos retirar el post.");
    } finally {
      setWithdrawing(false);
    }
  }

  return (
    <div className="space-y-10">
      <div className="max-w-3xl">
        <h1 className="text-3xl">Social</h1>
        <p className="mt-2 text-muted-foreground">
          Lo que publicás acá lo ven todos los equipos, y vos ves lo de ellos. Las reacciones son para darse aliento: no suman
          puntos ni arman ningún ranking.
        </p>
      </div>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] lg:items-start">
        <Section title="Publicar" className="lg:sticky lg:top-36">
          <Composer onPosted={reload} />
        </Section>

        <Section title="Lo último">
          {feed.data == null ? (
            feed.error ? <Failed message={feed.error} retry={reload} /> : <Loading />
          ) : feed.data.length === 0 ? (
            <Empty title="Todavía nadie publicó">Subí tu reel, video o post y que tu equipo sea el primero.</Empty>
          ) : (
            <div className="space-y-3">
              {feed.data.map((p) => {
                const own = p.team.id === session?.team_id;
                return (
                  <PostCard
                    key={p.id}
                    post={p}
                    stickers={stickers.data ?? []}
                    verticals={verticals.data?.verticals ?? []}
                    own={own}
                    busy={busy?.post === p.id ? busy.sticker : null}
                    onToggle={(s, on) => toggle(p, s, on)}
                    action={
                      own ? (
                        <Button variant="ghost" size="sm" onClick={() => setWithdraw(p)}>
                          Retirar
                        </Button>
                      ) : undefined
                    }
                  />
                );
              })}
            </div>
          )}
        </Section>
      </div>

      <Dialog open={withdraw != null} onOpenChange={(o) => !o && !withdrawing && setWithdraw(null)}>
        <DialogContent className="gap-5 border bg-surface p-6 sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="text-xl font-semibold">¿Retirás este post?</DialogTitle>
            <DialogDescription className="text-base">
              Deja de verse para todos los equipos y se pierden sus reacciones. No se puede deshacer.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="-mx-6 -mb-6 bg-transparent px-6 pb-6">
            <Button variant="outline" onClick={() => setWithdraw(null)} disabled={withdrawing}>
              Volver
            </Button>
            <Button variant="destructive" onClick={confirmWithdraw} disabled={withdrawing}>
              {withdrawing ? "Retirando…" : "Retirar"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
