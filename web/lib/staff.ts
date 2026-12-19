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
  /** Organizer panel only: launches run and extra launches granted (#195). */
  launches_done?: number;
  extra_launches?: number;
  /** Organizer panel only: the team's cash balance (#196). */
  cash_usd?: number;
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

export type AgentStatus = {
  enabled: boolean;
  spent_usd: string;
  cap_usd: string;
  /** Hard ceiling of the runtime override (GTMLAB_SPEND_CAP_MAX_USD). */
  max_cap_usd: string;
  /** 80% of the cap. */
  warning: boolean;
  /** 95% of the cap. */
  critical: boolean;
  over_cap: boolean;
};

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

/* ---- consultor's market tools (spec 003 FR-11, FR-12, BR-09; routers/market.py) ---- */

/** `GET /organizer/market/catalog`: query options from config/market.yaml. */
export type MarketCatalog = {
  zones: { id: string }[];
  age_bands: { id: string; min: number; max: number }[];
  nse: { id: string; label_es: string }[];
  interests: { id: string; label_es: string; vertical: string }[];
};

export type SegmentDim = "zone" | "age_band" | "nse";

/** `GET /organizer/market/attributes` item. Prevalences are 0–1. */
export type MarketAttribute = {
  key: string;
  label_es: string;
  prevalence: number;
  by_segment: Partial<Record<SegmentDim, Record<string, number>>>;
  source: string;
  added_by: string | null;
  added_at: string | null;
};

export type MarketQuery = {
  zone?: string;
  age_min?: number;
  age_max?: number;
  nse?: string[];
  interests?: string[];
  attributes?: string[];
};

/** `POST /organizer/market/query`. Breakdowns list every segment in config order, zeros included. */
export type MarketQueryResult = {
  count: number;
  total: number;
  by_zone: Record<string, number>;
  by_age: Record<string, number>;
  by_nse: Record<string, number>;
};

/** `GET /organizer/market/gaps` item, newest first. */
export type MarketGap = { team_id: string; question: string; asked_at: string; target: string | null; filled: boolean };

export const SEGMENT_ES: Record<SegmentDim, string> = { zone: "Zona", age_band: "Franja de edad", nse: "NSE" };

/* ---- slide sorpresa (spec 003 FR-10, design §7; surprise.py) ---- */

export type SlideLaunch = { launch_no: number; conversion: number | null; buyers: number | null };

/** `GET /organizer/teams/{id}/surprise-slide`; 404 when the team has no decisions. `conversion` is a percentage. */
export type SurpriseSlide = {
  decision: { id: string; kind: string; summary: string; alternatives: string[]; rationale: string; at: string };
  evidence: { type?: string; id?: string; [k: string]: unknown }[];
  before: SlideLaunch | null;
  after: SlideLaunch | null;
  reason_es: string;
};

/* ---- diario de la noche (spec 003 FR-14, BR-11; routers/market_events.py) ---- */

/** Factor bounds accepted by `POST /organizer/market/events` (engine/events.py FACTOR_MIN/MAX). */
export const FACTOR_MIN = 0.5;
export const FACTOR_MAX = 1.5;

/**
 * `GET /organizer/market/events` item, newest first. Withdrawals are rows too: `withdraws` is the
 * id they cancel (and `params.factor` the inverse, for the log). `withdrawn_by` is the id of the
 * withdrawal that cancelled this event, or null.
 */
export type MarketEvent = {
  id: number;
  kind: "budget_shift";
  /** Withdrawals carry no factor (`{}`): the engine drops the withdrawn event (#170). */
  params: { factor?: number };
  headline_es: string;
  body_es: string;
  published_by: string;
  published_at: string;
  withdraws: number | null;
  case_id: string | null;
  withdrawn_by: number | null;
};

export type MarketEventIn = { kind: "budget_shift"; params: { factor: number }; headline_es: string; body_es: string };

/** Same wording as the backend's `pct_change_es`: 'bajó un 15 %', 'subió un 12,5 %', 'no cambió'. */
export function pctChangeEs(factor: number): string {
  const p = Math.round(Math.abs(factor - 1) * 1000) / 10;
  if (p === 0) return "no cambió";
  const n = p.toFixed(1).replace(/\.0$/, "").replace(".", ",");
  return `${factor < 1 ? "bajó" : "subió"} un ${n} %`;
}

/** The case text teams get (routers/market_events.py `_narrative`). */
export function diarioNarrative(body_es: string, factor: number): string {
  const impact = `El presupuesto de los consumidores ${pctChangeEs(factor)}. Impacta en tus próximos lanzamientos y encuestas, no en los que ya corriste.`;
  return body_es.trim() ? `${body_es.trim()}\n\n${impact}` : impact;
}

/* ---- alliances (spec 003 FR-16, BR-12, OQ-09; routers/alliances.py) ---- */

/** `GET /organizer/alliances` item, oldest first, dissolved ones included. */
export type Alliance = {
  id: number;
  teams: [{ id: string; name: string }, { id: string; name: string }];
  created_at: string;
  active: boolean;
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

/** `GET /organizer/staff` item (#157). Never carries a code. */
export type StaffAccount = {
  id: string;
  role: "juror" | "mentor";
  name: string;
  code_hint: string | null;
  created_at: string | null;
  last_login_at: string | null;
  disabled_at: string | null;
  status: "active" | "disabled";
};

/** `GET /organizer/teams/accounts` item (#157). Only the last two characters of the code. */
export type TeamAccount = {
  id: string;
  name: string;
  vertical_id: string | null;
  code_hint: string | null;
  last_login_at: string | null;
  disabled_at: string | null;
  status: "active" | "disabled";
};

/** `GET /organizer/security`: failed logins (no codes are stored). */
export type SecurityStatus = {
  failed_logins_1h: number;
  failed_logins_24h: number;
  organizer_failed_24h: number;
  last_failed_at: string | null;
  organizer_alert: boolean;
  failed_logins_1m: number;
  flood_alert: boolean;
};

/** A code the API returns once, after creating or rotating an account. */
export type IssuedCode = { title: string; name: string; code: string };

/** `GET /organizer/trusted-networks`: venue networks with looser login limits. */
export type TrustedNetworks = {
  networks: {
    id: number | null;
    cidr: string;
    label: string | null;
    source: "db" | "env";
    failed_5m: number;
  }[];
  my_ip: string;
  my_ip_trusted: boolean;
};
