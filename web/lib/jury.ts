"use client";

import { useCallback, useEffect, useState } from "react";
import { api, API_URL, ApiError, getSession } from "@/lib/api";
import { KIND_ES } from "@/lib/format";

/* ---- types (spec 004 design §4; copied here on purpose so jury/staff don't depend on team web) ---- */

export type Vertical = {
  id: string;
  name_es: string;
  tagline_es: string;
  description_es: string;
  icon: string;
  accent: string;
  full: boolean;
};

export type AchievementBranch = { id: string; title_es: string; description_es: string; icon: string };

export type AchievementNode = {
  id: string;
  branch: string;
  title_es: string;
  description_es: string;
  how_es: string;
  requires: string[];
  kind: "auto" | "staff";
  state: "unlocked" | "available" | "locked";
  unlocked_at: string | null;
  awarded_by: string | null;
  note: string | null;
  progress: { current: number; target: number } | null;
};

export type AchievementTree = {
  branches: AchievementBranch[];
  nodes: AchievementNode[];
  specialization: string | null;
  unlocked_count: number;
};

/** `GET /jury/teams` item. The 004 fields are optional so the list still works against an older backend. */
export type JuryTeam = {
  id: string;
  name: string;
  vertical_id?: string | null;
  specialization?: string | null;
  unlocked_count?: number;
};

export type ThreadMessage = { role: "user" | "assistant"; text: string; tools: string[] };
export type Thread = { messages: ThreadMessage[] };

export type Brief = { body_md: string; citations: string[]; generated_at: string; cached: boolean };

export type TimelineRow = { team_id: string; at: string; kind: string; ref: string; detail: Record<string, unknown> };

export type TeamCompany = {
  workspace: { version: number; fields: Record<string, unknown>; has_deck: boolean; updated_at?: string };
  form?: { version?: number; fields?: Record<string, unknown> } & Record<string, unknown>;
} & Record<string, unknown>;

/* ---- rubric (spec 003 FR-02, design §4 Jury) ---- */

export type RubricCriterion = {
  id: string;
  title_es: string;
  question_es: string;
  /** Keys come as strings over JSON ("1".."5"). */
  anchors: Record<string, string>;
  /** Evidence sources (FR-03). Empty = judged on the pitch only. */
  evidence: string[];
};

export type Rubric = {
  criteria: RubricCriterion[];
  weights: Record<string, number>;
  tie_margin: number;
  closed: boolean;
};

export type MyScore = { score: number; note: string | null; at: string };
/** `GET /jury/teams/{id}/scores`: the calling juror's latest score per criterion. */
export type MyScores = Record<string, MyScore>;

export const SCORES = [1, 2, 3, 4, 5] as const;

/** How many of the rubric's criteria this sheet has a score for. */
export function scoredCount(rubric: Rubric | null | undefined, sheet: MyScores | null | undefined): number {
  if (!rubric || !sheet) return 0;
  return rubric.criteria.filter((c) => sheet[c.id] != null).length;
}

/** Σ weight × score over the scored criteria, and the maximum it can reach (FR-04). */
export function weightedTotal(rubric: Rubric, sheet: MyScores | null | undefined): { total: number; max: number } {
  let total = 0;
  let max = 0;
  for (const c of rubric.criteria) {
    const w = rubric.weights[c.id] ?? 1;
    max += w * 5;
    const s = sheet?.[c.id]?.score;
    if (s != null) total += w * s;
  }
  return { total, max };
}

/* ---- evidence (spec 003 FR-03, agent evidence.py) ---- */

export type EvidenceRef = { type: string; id: string; title_es: string; link: string | null };

export type EvidenceItem = {
  type: string;
  id: string;
  at: string;
  title_es: string;
  summary_es: string;
  link: string | null;
  refs: EvidenceRef[];
};

/** Evidence fragment type → timeline row kind (agent migrations, `timeline` view). */
const EVIDENCE_TO_TIMELINE: Record<string, string> = {
  decision: "decision",
  case_resolution: "case_resolved",
  case: "case_fired",
  launch: "launch",
  form: "form_version",
  submission: "submission",
};

/** A timeline row's key, as the side panel's timeline marks it. */
export const timelineKey = (kind: string, ref: string) => `${kind}:${ref}`;

/**
 * Where an evidence link points inside the jury app. Links follow evidence.py:
 * `/jurado?team=<id>&tab=<timeline|cash>#<type>-<id>`. Only items that are timeline rows can be
 * shown (the jury app has no cash ledger view), so anything else returns null and is shown as text.
 */
export function evidenceTarget(link: string | null | undefined): { team: string; highlight: string } | null {
  if (!link) return null;
  let url: URL;
  try {
    url = new URL(link, "http://x");
  } catch {
    return null;
  }
  const team = url.searchParams.get("team");
  if (url.pathname !== "/jurado" || !team || url.searchParams.get("tab") !== "timeline") return null;
  const frag = decodeURIComponent(url.hash.slice(1));
  const dash = frag.indexOf("-");
  if (dash <= 0) return null;
  const kind = EVIDENCE_TO_TIMELINE[frag.slice(0, dash)];
  const id = frag.slice(dash + 1);
  if (!kind || !id) return null;
  return { team, highlight: timelineKey(kind, id) };
}

/* ---- copy ---- */

export const TOOL_ES: Record<string, string> = {
  get_timeline: "Consultando la línea de tiempo",
  get_decision: "Leyendo una decisión",
  get_submission: "Revisando una entrega",
  get_traction: "Mirando la tracción",
  get_achievements: "Revisando los logros",
};
export const toolLabel = (name: string) => TOOL_ES[name] ?? "Consultando datos del equipo";

export const SUGGESTIONS = [
  "¿Qué evidencia usaron para elegir su ICP?",
  "¿Pivotearon? ¿Por qué?",
  "¿Cómo cambió su precio entre lanzamientos?",
  "¿En qué se especializaron?",
];

const VERDICT_ES: Record<string, string> = { approved: "aprobada", needs_work: "a mejorar", rejected: "rechazada" };

/** One line per timeline row, for the compact list in the side panel. */
export function describeRow(r: TimelineRow): { title: string; detail?: string } {
  const d = r.detail ?? {};
  const s = (k: string) => (d[k] == null || d[k] === "" ? undefined : String(d[k]));
  switch (r.kind) {
    case "decision":
      return { title: `Decisión · ${KIND_ES[s("kind") ?? ""] ?? "Otra"}`, detail: s("summary") };
    case "submission":
      return { title: `Entrega ${s("checkpoint_id") ?? ""}${d.late ? " (tarde)" : ""}`.trim() };
    case "ruling":
      return { title: `Fallo del jurado: ${VERDICT_ES[s("verdict") ?? ""] ?? s("verdict") ?? "—"}`, detail: s("comment") };
    case "case_fired":
      return { title: "Le llegó un caso", detail: s("case_id") };
    case "case_resolved":
      return { title: `Resolvió un caso${d.late ? " (tarde)" : ""}`, detail: s("chosen") };
    case "form_version":
      return { title: `Formulario v${r.ref}` };
    case "launch": {
      const buyers = s("buyers");
      return { title: `Lanzamiento ${r.ref}`, detail: buyers != null ? `${buyers} compradores` : undefined };
    }
    case "retro":
      return { title: `Retro del lanzamiento ${s("launch_no") ?? ""}`.trim(), detail: s("change") };
    default:
      return { title: r.kind };
  }
}

/** Citation keys the brief and Q&A use: `d:` decision, `c:` other timeline row (design brief.py). */
export const CITE_RE = /\[((?:d|c|l|s|decision|submission|case|launch|retro|ruling):[A-Za-z0-9-]+)\]/;

export function citeLabel(key: string): { label: string; ref: string; kind: string } {
  const [kind, ref] = key.split(":");
  const label =
    kind === "d" || kind === "decision"
      ? "Decisión"
      : kind === "submission" || kind === "s"
        ? "Entrega"
        : kind === "case"
          ? "Caso"
          : kind === "launch" || kind === "l"
            ? "Lanzamiento"
            : kind === "retro"
              ? "Retro"
              : "Registro";
  return { label, ref, kind };
}

/* ---- data ---- */

/**
 * Like `useApi`, but data is tied to the path it came from, so switching teams never shows the
 * previous team's data while the new one loads. `null` path = idle.
 */
const cache = new Map<string, unknown>(); // stale-while-revalidate across tab switches

export function useResource<T>(path: string | null) {
  const [state, setState] = useState<{ path: string; data: T | null; error: ApiError | null } | null>(() =>
    path && cache.has(path) ? { path, data: cache.get(path) as T, error: null } : null,
  );
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    api<T>(path).then(
      (data) => {
        cache.set(path, data);
        if (live) setState({ path, data, error: null });
      },
      (e) => live && setState({ path, data: null, error: e instanceof ApiError ? e : new ApiError(0, "Error") }),
    );
    return () => {
      live = false;
    };
  }, [path, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  const mine = state && state.path === path ? state : null;
  const cached = !mine && path && cache.has(path) ? (cache.get(path) as T) : null;
  return {
    data: mine?.data ?? cached,
    error: mine?.error ?? null,
    loading: path != null && mine == null && cached == null,
    reload,
  };
}

/** The deck is behind the bearer token, so fetch it and open a blob URL (a plain link would 401). */
export async function openDeck(teamId: string): Promise<void> {
  const win = window.open("", "_blank"); // opened synchronously so the popup isn't blocked
  try {
    const res = await fetch(`${API_URL}/jury/teams/${encodeURIComponent(teamId)}/deck`, {
      headers: { Authorization: `Bearer ${getSession()?.token ?? ""}` },
    });
    if (!res.ok) {
      const b = await res.json().catch(() => null);
      throw new ApiError(res.status, typeof b?.detail === "string" ? b.detail : "No pudimos abrir el deck.");
    }
    const url = URL.createObjectURL(await res.blob());
    if (win) win.location.href = url;
    else window.open(url, "_blank");
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (e) {
    win?.close();
    throw e instanceof ApiError ? e : new ApiError(0, "No hay conexión con el servidor.");
  }
}

export function branchTitle(branches: AchievementBranch[] | null | undefined, id: string | null | undefined): string | null {
  if (!id) return null;
  return branches?.find((b) => b.id === id)?.title_es ?? id.charAt(0).toUpperCase() + id.slice(1);
}
