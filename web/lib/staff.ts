"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { AchievementBranch } from "@/lib/jury";

/**
 * Loads `path` and reloads it every `ms` while the tab is visible. A failed poll keeps the last
 * good data and sets `error`, so a blip doesn't blank a board staff is reading.
 */
export function usePolled<T>(path: string, ms: number) {
  const [state, setState] = useState<{ data: T | null; error: ApiError | null }>({ data: null, error: null });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    api<T>(path).then(
      (data) => live && setState({ data, error: null }),
      (e) => live && setState((s) => ({ data: s.data, error: e instanceof ApiError ? e : new ApiError(0, "Error") })),
    );
    return () => {
      live = false;
    };
  }, [path, tick]);
  useEffect(() => {
    const t = setInterval(() => document.visibilityState === "visible" && setTick((n) => n + 1), ms);
    return () => clearInterval(t);
  }, [ms]);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  return { ...state, reload };
}

/** `GET /organizer/teams` item (FR-18 of 001 + the 004 fields; `open_cases` only if the backend adds it). */
export type StaffTeam = {
  id: string;
  name: string;
  last_activity: string | null;
  open_flags?: number;
  spent_usd?: string;
  checkpoints?: { id: string; status: string; late: boolean; minutes_left: number | null }[];
  vertical_id?: string | null;
  specialization?: string | null;
  unlocked_count?: number;
  open_cases?: number;
};

/** `GET /organizer/achievements` (design §4). */
export type AchievementsOverview = {
  branches: AchievementBranch[];
  achievements: { id: string; branch: string; title_es: string; kind: "auto" | "staff" }[];
  teams: {
    team_id: string;
    name: string;
    vertical_id: string | null;
    unlocked: string[];
    specialization: string | null;
    unlocked_count: number;
  }[];
};

export type AgentStatus = { enabled: boolean; spent_usd: string };

/** Body of `POST /staff/messages` (routers/event.py MessageIn). `targets: null` = every team. */
export type StaffMessageIn = {
  body: string;
  level: "info" | "urgent";
  targets: string[] | null;
  link: string | null;
};

/** `GET /messages` as seen by staff. */
export type SentMessage = {
  id: string;
  body: string;
  level: "info" | "urgent";
  link: string | null;
  from_role: string;
  created_at: string;
  targets: string[] | null;
  sent_by: string;
  withdrawn_at: string | null;
};

/* ---- scores (spec 003 FR-04, FR-05; routers/rubric.py) ---- */

/** `GET /jury/rubric`: only what the board needs. */
export type Rubric = {
  criteria: { id: string; title_es: string }[];
  weights: Record<string, number>;
  tie_margin: number;
  closed: boolean;
};

/** `GET /organizer/scores` team row. `total` is null until a juror completes the six criteria. */
export type ScoreRow = {
  id: string;
  name: string;
  total: number | null;
  by_criterion: Record<string, number>;
  jurors_scored: number;
};

export type TieDetail = {
  teams: [string, string];
  diff: number;
  resolved: boolean;
  winner: string | null;
  reason: string | null;
};

/** `GET /organizer/scores`. Teams come ranked (null totals last). */
export type Scoreboard = {
  teams: ScoreRow[];
  ties: [string, string, number][];
  tie_details: TieDetail[];
  closed: boolean;
};

/** `GET /organizer/tiebreaks` item (newest first). */
export type Tiebreak = {
  id: number | string;
  teams: string[];
  winner: string;
  reason: string;
  created_by: string;
  created_at: string;
};

export const ROLE_ES: Record<string, string> = {
  organizer: "Organización",
  mentor: "Mentor",
  juror: "Jurado",
};

/** Links a message may carry (MessageIn.link pattern `^/equipo/[a-z]+$`). */
export const MESSAGE_LINKS: { value: string; label: string }[] = [
  { value: "", label: "Sin link" },
  { value: "/equipo/lab", label: "Lab" },
  { value: "/equipo/casos", label: "Casos" },
  { value: "/equipo/metricas", label: "Mercado" },
  { value: "/equipo/caja", label: "Caja" },
  { value: "/equipo/decisiones", label: "Decisiones" },
  { value: "/equipo/demo", label: "Pitch" },
  { value: "/equipo/logros", label: "Logros" },
];
