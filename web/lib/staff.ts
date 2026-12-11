"use client";

import type { AchievementBranch } from "@/lib/jury";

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
