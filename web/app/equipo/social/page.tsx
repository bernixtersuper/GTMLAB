"use client";

import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Failed } from "@/components/kit";
import { PublishButton, ReelsFeed, ReelsSkeleton, type ReelItem } from "@/components/reels/feed";
import { PostDialog, POST_KIND_ES } from "@/components/reels/publish-dialogs";
import { postVertical } from "@/components/social-post";
import { Button } from "@/components/ui/button";
import { Dialog, DialogConfirmFooter, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, post, useApi } from "@/lib/api";
import { useTeam } from "@/lib/team";
import type { FeedPost, Sticker, Vertical } from "@/lib/types";

/** Spec 003 FR-08, FR-09, BR-10: the one place every team sees every team, as a reels feed. */

const POLL_MS = 10_000; // another team's post shows within 10 s (FR-08, 002/NFR-07)

export default function Social() {
  const { session } = useTeam();
  const feed = useApi<FeedPost[]>("/feed");
  const stickers = useApi<Sticker[]>("/stickers");
  const verticals = useApi<{ verticals: Vertical[] }>("/verticals");
  const [busy, setBusy] = useState<{ key: string; id: string } | null>(null);
  const [withdraw, setWithdraw] = useState<FeedPost | null>(null);
  const [withdrawing, setWithdrawing] = useState(false);
  const [composing, setComposing] = useState(false);
  const { reload } = feed;

  useEffect(() => {
    const t = setInterval(() => {
      if (document.visibilityState === "visible") reload();
    }, POLL_MS);
    return () => clearInterval(t);
  }, [reload]);

  async function toggle(it: ReelItem, sticker: string, on: boolean) {
    setBusy({ key: it.key, id: sticker });
    try {
      const path = `/posts/${encodeURIComponent(it.key)}/reactions`;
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

  const items = useMemo<ReelItem[]>(
    () =>
      (feed.data ?? []).map((p) => {
        const own = p.team.id === session?.team_id;
        const v = postVertical(p.team.vertical, verticals.data?.verticals ?? []);
        return {
          key: p.id,
          team: { id: p.team.id, name: p.team.name },
          vertical: v,
          kind: POST_KIND_ES[p.kind] ?? p.kind,
          own,
          caption: p.caption,
          url: p.url,
          hasDeck: false,
          createdAt: p.created_at,
          reactions: p.reactions,
          mine: p.mine,
          action: own ? (
            <Button variant="ghost" size="sm" className="shrink-0 text-white/70 hover:text-white" onClick={() => setWithdraw(p)}>
              Retirar
            </Button>
          ) : undefined,
        };
      }),
    [feed.data, session?.team_id, verticals.data],
  );
  const reactions = useMemo(() => (stickers.data ?? []).map((s) => ({ id: s.id, label: s.label_es })), [stickers.data]);

  return (
    <div className="space-y-5 lg:space-y-6">
      <div className="hidden items-start gap-4 sm:flex">
        <div className="max-w-3xl flex-1">
          <h1 className="text-3xl">Social</h1>
          <p className="mt-2 text-muted-foreground">
            Lo que publicás acá lo ven todos los equipos, y vos ves lo de ellos. Las reacciones son para darse aliento: no suman puntos ni arman ningún ranking.
          </p>
        </div>
        <div className="ml-auto"><PublishButton label="Publicar" onClick={() => setComposing(true)} /></div>
      </div>
      <h1 className="sr-only sm:hidden">Social</h1>

      {feed.data == null || stickers.data == null ? (
        feed.error || stickers.error ? <Failed message={(feed.error ?? stickers.error) as string} retry={() => (reload(), stickers.reload())} /> : <ReelsSkeleton />
      ) : items.length === 0 ? (
        <div className="mx-auto max-w-[460px] rounded-2xl border border-dashed border-fuchsia-400/40 bg-black px-6 py-14 text-center shadow-[0_0_40px_rgb(155_92_255/0.15)]">
          <p className="text-xl font-medium">Todavía nadie publicó</p>
          <p className="mt-2 text-muted-foreground">Subí tu reel, video o post y que tu equipo sea el primero.</p>
          <Button variant="confirm" className="mt-5" onClick={() => setComposing(true)}>
            Publicar
          </Button>
        </div>
      ) : (
        <div className="-mb-6 lg:-mb-8">
          <ReelsFeed items={items} reactions={reactions} busy={busy} onToggle={toggle} />
        </div>
      )}

      {items.length > 0 && <PublishButton floating label="Publicar" onClick={() => setComposing(true)} />}
      <PostDialog open={composing} onOpenChange={setComposing} onPosted={reload} />

      <Dialog open={withdraw != null} onOpenChange={(o) => !o && !withdrawing && setWithdraw(null)}>
        <DialogContent className="gap-5 border bg-surface p-6 sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="text-xl font-semibold">¿Retirás este post?</DialogTitle>
            <DialogDescription className="text-base">Deja de verse para todos los equipos y se pierden sus reacciones. No se puede deshacer.</DialogDescription>
          </DialogHeader>
          <DialogConfirmFooter
            className="-mx-6 -mb-6 bg-transparent px-6 pb-6"
            onCancel={() => setWithdraw(null)}
            onConfirm={confirmWithdraw}
            cancelDisabled={withdrawing}
            confirmDisabled={withdrawing}
            confirmLabel={withdrawing ? "Retirando…" : "Retirar"}
          />
        </DialogContent>
      </Dialog>
    </div>
  );
}
