export type FormFields = {
  name?: string;
  problem?: string;
  value_prop?: string;
  icp?: string;
  price_usd?: number;
  pricing_model?: string;
  card_fee_pct?: number;
  variable_cost_usd?: number;
  zones?: string[];
  channels?: string[];
};

export type FormVersion = {
  version: number;
  created_at: string;
  fields: FormFields;
  case_instance_id: string | null;
  decision_id: string | null;
  created_by: string;
};

export type FormState = {
  version: number;
  fields: FormFields;
  versions: FormVersion[];
  zones: string[];
  expansion_cost_usd: number;
};

export type Evidence = { type: string; id: string };

export type CaseQuestion = { key: string; label_es: string };

export type Resolution = {
  id: string;
  created_at: string;
  late: boolean;
  chosen: string;
  diagnosis: string;
  rationale: string;
  options: { label: string; pros?: string; cons?: string }[];
  answers: Record<string, string>;
  evidence: Evidence[];
  form_version: number | null;
  form_changes: FormFields;
};

export type Case = {
  id: string;
  case_id: string;
  title: string;
  category: string;
  required: boolean;
  live: boolean;
  narrative: string;
  questions: CaseQuestion[];
  form_fields: string[];
  options_hint: string[];
  shown_at: string;
  due_at: string | null;
  minutes_left: number | null;
  status: "open" | "resolved" | "expired";
  trigger_values: Record<string, unknown> | null;
  sender: Sender | null;
  exhibit: Exhibit | null;
  resolution: Resolution | null;
};

export type ZoneRow = { zone: string; reached: number; buyers: number; conversion: number };
export type ChannelRow = {
  channel: string;
  spend_usd: number;
  reached: number;
  buyers: number;
  cac: number;
};
export type Reason = { code: string; label_es: string; count: number };

export type Launch = {
  launch_no: number;
  form_version: number;
  budget_usd: number;
  ran_at: string;
  traction: {
    reach: number;
    buyers: number;
    conversion: number;
    cac: number;
    revenue_usd: number;
    ltv_usd?: number;
    pmf_pct?: number;
    by_zone?: ZoneRow[];
    by_channel?: ChannelRow[];
    reasons?: Reason[];
  };
};

export type CashEntry = {
  at: string;
  amount_usd: number;
  category: string;
  reason: string;
  ref: string | null;
};

export type Cash = {
  balance_usd: number;
  entries: CashEntry[];
  spend_by_category: Record<string, number>;
  avg_launch_spend_usd: number | null;
  runway_launches: number | null;
};

export type Decision = {
  id: string;
  created_at: string;
  kind: string;
  summary: string;
  alternatives: string[];
  rationale: string;
  evidence: Evidence[];
  author: "team" | "agent";
  source: string;
  supersedes: string | null;
};

export type Hypothesis = {
  id: string;
  statement: string;
  riskiest: boolean;
  created_at: string;
  status: "open" | "validated" | "invalidated";
  note: string | null;
  evidence: Evidence[];
  changed_at: string | null;
};

export type Retro = {
  launch_no: number;
  expected: string;
  happened: string;
  change: string;
  created_at: string;
};

export type Workspace = {
  version: number;
  fields: { name?: string; tagline?: string; description?: string; landing_url?: string; notes?: string };
  has_deck: boolean;
  updated_at?: string;
};

export type Checkpoint = {
  id: string;
  title: string;
  due_at: string;
  minutes_left: number;
  deliverables: { key: string; label_es: string; required: boolean }[];
  status: string;
  late: boolean;
  juror_comment: string | null;
};


// ---- spec 002 rev 2 (design §9) ----

export type ScheduleKind = "stage" | "checkpoint" | "launch_close" | "event" | "pitch";

export type ScheduleItem = {
  id: string;
  kind: ScheduleKind;
  title_es: string;
  starts_at: string;
  ends_at: string | null;
  checkpoint_id: string | null;
  launch_no: number | null;
};

export type Schedule = {
  version: number;
  now: string;
  items: ScheduleItem[];
  current: string | null;
  next_deadline: string | null;
  minutes_to_next: number | null;
  started: boolean;
  finished: boolean;
};

export type StaffMessage = {
  id: string;
  body: string;
  level: "info" | "urgent";
  link: string | null;
  from_role: "organizer" | "mentor" | "juror";
  created_at: string;
};

export type Sender = { name_es: string; role_es: string };
export type Exhibit = "zone_conversion" | "channel_cac" | "unit_margin" | "cash_runway" | "none";


// ---- spec 004 (design §4) ----

export type Vertical = {
  id: string;
  name_es: string;
  tagline_es: string;
  description_es: string;
  /** lucide icon name, e.g. "graduation-cap" */
  icon: string;
  /** CSS colour for the picker glow (NFR-02) */
  accent: string;
  full: boolean;
};

export type VerticalChoice = { vertical: Vertical | null; chosen_at: string | null };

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
  /** award time for staff nodes; null for auto */
  unlocked_at: string | null;
  awarded_by: string | null;
  note: string | null;
  progress: { current: number; target: number } | null;
};

export type AchievementTree = {
  branches: AchievementBranch[];
  nodes: AchievementNode[];
  /** branch id; null on tie or zero */
  specialization: string | null;
  unlocked_count: number;
};



// ---- spec 003 (design §4) ----

/** `GET /consigna` (FR-07): the apertura script, requirements §6. `text_md` is light markdown. */
export type Consigna = { title_es: string; items: { n: number; text_md: string }[] };


export type SurveyKind = "interest" | "behaviour" | "hypothetical" | "attribute";

/** One segment of a survey breakdown: sampled personas in it and how many said yes. */
export type SurveyBucket = { id: string; n: number; yes: number };

/** `GET /surveys` item and `POST /surveys` response (FR-13, design §2.7). */
export type Survey = {
  id: number;
  team_id: string;
  launch_window: number;
  question_kind: SurveyKind;
  target: string | null;
  wording: string;
  created_at: string;
  sample_size: number;
  yes: number;
  share: number;
  by_zone: SurveyBucket[];
  by_age: SurveyBucket[];
  by_nse: SurveyBucket[];
  /** The market doesn't have the data point yet (BR-09): nobody says yes, staff research it. */
  gap: boolean;
  /** Only on `POST`: the team already asked this, so it got the stored answer. */
  repeated?: boolean;
};

/** `GET /surveys/options`: what the composer needs (OQ-08). */
export type SurveyOptions = {
  kinds: SurveyKind[];
  interests: { id: string; label_es: string; vertical: string }[];
  sample_size: number;
  cost_usd: number;
  cap_per_window: number;
  launch_window: number;
  used: number;
};


export type PostKind = "reel" | "video" | "post";

/** `GET /stickers` (FR-09): fixed set from config/social.yaml. */
export type Sticker = { id: string; label_es: string; emoji: string };

/** `GET /feed` and `GET /jury/teams/{id}/posts` item (FR-08, FR-09, BR-10: public on purpose). */
export type FeedPost = {
  id: string;
  /** `vertical` may come as the vertical object, its id, or null until the backend fills it. */
  team: { id: string; name: string; vertical: Vertical | string | null };
  kind: PostKind;
  url: string;
  caption: string;
  created_at: string;
  /** Count per sticker id, every configured sticker present. */
  reactions: Record<string, number>;
  /** Stickers the viewer's team dropped on this post. */
  mine: string[];
};
