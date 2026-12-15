"use client";

import { Failed } from "@/components/kit";
import { PostCard } from "@/components/social-post";
import { useResource, type Vertical } from "@/lib/jury";
import type { FeedPost, Sticker } from "@/lib/types";

/**
 * Spec 003 FR-06: a team's social posts, read-only, for the jury. Colour only: never a rubric
 * input, and reactions are a social signal, not a score (BR-10).
 */
export function TeamPosts({ teamId, vertical }: { teamId: string; vertical: Vertical | null }) {
  const posts = useResource<FeedPost[]>(`/jury/teams/${encodeURIComponent(teamId)}/posts`);
  const stickers = useResource<Sticker[]>("/stickers");
  return (
    <section>
      <div className="mb-2 flex items-baseline justify-between">
        <p className="text-sm font-medium text-muted-foreground">Contenido (color, no puntaje)</p>
        {posts.data && <span className="num text-sm text-faint">{posts.data.length}</span>}
      </div>
      {posts.error ? (
        <Failed message={posts.error.message} retry={posts.reload} />
      ) : !posts.data ? (
        <div className="h-16 animate-pulse rounded-xl bg-surface-2" aria-busy="true" />
      ) : !posts.data.length ? (
        <p className="text-sm text-muted-foreground">No publicó contenido en la pestaña social.</p>
      ) : (
        <div className="space-y-2">
          {posts.data.map((p) => (
            <PostCard
              key={p.id}
              post={{ ...p, team: { ...p.team, vertical: vertical ?? p.team.vertical } }}
              stickers={stickers.data ?? []}
              verticals={vertical ? [vertical] : []}
              readOnly
              compact
            />
          ))}
        </div>
      )}
    </section>
  );
}
