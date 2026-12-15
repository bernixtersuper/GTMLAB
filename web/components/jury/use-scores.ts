"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { MyScore, MyScores } from "@/lib/jury";

const path = (team: string) => `/jury/teams/${encodeURIComponent(team)}/scores`;

/**
 * The calling juror's own sheet for every team (spec 003 FR-02). Loaded once per team when the
 * list arrives, so the sidebar can show progress across the 10 teams without a new endpoint.
 * Writes are queued per (team, criterion) so a quick 3 → 4 never lands out of order: the backend
 * appends a row per PUT and the latest one counts (FR-04).
 */
export function useMyScores(teamIds: string[] | null, enabled: boolean) {
  const [sheets, setSheets] = useState<Record<string, MyScores>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [closed, setClosed] = useState(false);
  const requested = useRef(new Set<string>());
  const queues = useRef(new Map<string, Promise<unknown>>());

  const load = useCallback((team: string) => {
    requested.current.add(team);
    setErrors((x) => Object.fromEntries(Object.entries(x).filter(([k]) => k !== team)));
    api<MyScores>(path(team)).then(
      (sheet) => setSheets((s) => ({ ...s, [team]: { ...sheet, ...s[team] } })),
      (e) => {
        requested.current.delete(team);
        setErrors((x) => ({ ...x, [team]: e instanceof Error ? e.message : "No pudimos cargar tu puntaje." }));
      },
    );
  }, []);

  const key = teamIds?.join(",") ?? "";
  useEffect(() => {
    if (!enabled || !key) return;
    for (const team of key.split(",")) if (!requested.current.has(team)) load(team);
  }, [enabled, key, load]);

  const save = useCallback((team: string, criterion: string, score: number, note: string | null): Promise<MyScore> => {
    const q = `${team}:${criterion}`;
    const run = (queues.current.get(q) ?? Promise.resolve())
      .catch(() => {})
      .then(() =>
        api<MyScore & { criterion: string }>(`${path(team)}/${encodeURIComponent(criterion)}`, {
          method: "PUT",
          body: JSON.stringify({ score, note }),
        }),
      )
      .then(
        (row) => {
          const value: MyScore = { score: row.score, note: row.note, at: row.at };
          setSheets((s) => ({ ...s, [team]: { ...s[team], [criterion]: value } }));
          return value;
        },
        (e) => {
          if (e instanceof ApiError && e.status === 409) setClosed(true);
          throw e;
        },
      );
    queues.current.set(q, run);
    return run;
  }, []);

  return { sheets, errors, closed, load, save };
}
