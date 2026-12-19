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
  /** Market-wide defaults from the config; teams do not enter them. */
  card_fee_pct: number;
  variable_cost_usd: number;
};

export type Evidence = { type: string; id: string };

export type CaseQuestion = { key: string; label_es: string };

/** A juror ruling on a case resolution (spec 002 FR-10). Teams get it only after the event, without `juror_id`. */
export type CaseRuling = {
  id: string;
  verdict: "approved" | "needs_work" | "rejected";
  comment: string | null;
  created_at: string;
  juror_id?: string;
};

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
  /** Missing while the event runs (teams) and for mentors. */
  rulings?: CaseRuling[];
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

/** One short review or complaint after a launch (spec 002 FR-25). `code` is an engine reason code, or `bought` for a buyer. */
export type FeedbackItem = {
  code: string;
  kind: "buyer" | "non_buyer";
  persona_id?: string;
  zone: string;
  age: number;
  text_es: string;
};

/** One influencer or event buy in a launch budget (spec 003 design §2.4). `shared_with`: ally team id (FR-16). */
export type ChannelBuy = { id: string; shared_with?: string | null };

/** `POST /launches` body and `launch.budget` (spec 003 design §2.4). */
export type LaunchBudget = {
  instagram_usd: number;
  tiktok_usd: number;
  influencers: ChannelBuy[];
  events: ChannelBuy[];
};

/** `launch.traction` (spec 003 design §2.5). Optional keys are missing on pre-engine rows. */
export type Traction = {
  reach: number;
  buyers: number;
  conversion: number;
  cac: number;
  revenue_usd: number;
  clicks?: number;
  /** False when nobody bought: `cac` is 0 then and means "undefined", not "free". */
  cac_defined?: boolean;
  ltv_usd?: number;
  /** Null when CAC is 0 (no spend or no buyers). */
  ltv_cac?: number | null;
  /** Share of buyers with affinity ≥ 85 (Sean Ellis proxy), 0–100. */
  pmf_pct?: number;
  spend_usd?: number;
  by_zone?: ZoneRow[];
  /** Includes a "Boca a boca" row (spend 0) when there were referrals. */
  by_channel?: ChannelRow[];
  reasons?: Reason[];
  /** 3 to 6 reviews and complaints; missing on launches from before FR-25. */
  feedback?: FeedbackItem[];
  /** Referral round: `referred` personas reached by word of mouth, `buyers` of them bought. */
  referrals?: { buyers: number; referred: number };
  engine_version?: string;
  inputs_hash?: string;
};

export type Launch = {
  launch_no: number;
  form_version: number;
  budget_usd: number;
  ran_at: string;
  traction: Traction;
  /** Null on pre-engine rows. */
  budget?: LaunchBudget | null;
  /** Only on the `POST /launches` response: Spanish notes about buys that reached nobody. */
  warnings?: string[];
};

/** `GET /launches/window` (spec 003 FR-17, design §2.8): three windows; window n allows n launches in total (unused ones stack). */
export type LaunchWindow = {
  /** The team's next launch number (sequential); null once every launch is done. */
  next_launch_no: number | null;
  /** The window the clock is in (1..3); null after the last close or with no schedule. */
  window_no: number | null;
  /** Close of the current window (`cierre-l{window_no}`); null when no window is open. */
  closes_at: string | null;
  /** A window is open, whether or not this team can still launch in it. */
  open: boolean;
  /** Open window, launch left, and nothing launched in this window yet. */
  can_launch: boolean;
  /** No launch left for this window: `launches_done >= window_no`. */
  launched_in_window: boolean;
  /** When the next window opens (the current one's close); null in the last window. */
  next_opens_at: string | null;
  cash_usd: number;
  launches_done: number;
  /** Total launches the team may run: 3 plus the ones an organizer granted. */
  max_launches: number;
  /** Launch windows in the schedule (3). Missing on servers from before #195. */
  windows?: number;
  /** Extra launches an organizer granted (a launch lost to a bug). */
  extra_launches?: number;
  /** Launches the team can run now, in this window. */
  available?: number;
};

/** `GET /channels` (spec 003 design §2.4, §4). */
export type ChannelCatalogue = {
  ads: { id: string; label_es: string; cpc_usd: number; ctr: number }[];
  influencers: {
    id: string;
    name: string;
    interest: string;
    interest_label_es: string;
    followers: number;
    tier: "nano" | "micro";
    /** Null: every zone. */
    zones: string[] | null;
    cost_usd: number;
    est_reach: number;
  }[];
  events: { id: string; label_es: string; zone: string; cost_usd: number; reach: number }[];
};

/** `GET /alliance` (FR-16). 404 or `ally: null` means no alliance. */
export type Alliance = { ally: { id: string; name: string } | null };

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


/** Kinds of the pre-#78 questions. Rows with these kinds are `legacy` and keep their old shape. */
export type LegacySurveyKind = "interest" | "behaviour" | "hypothetical" | "attribute";
export type SurveyKind = LegacySurveyKind | "poll";

/** One segment of a legacy survey breakdown: sampled personas in it and how many said yes. */
export type SurveyBucket = { id: string; n: number; yes: number };

type SurveyBase = {
  id: number;
  team_id: string;
  launch_window: number;
  wording: string;
  created_at: string;
  sample_size: number;
  /** Only on `POST`: the team already asked this, so it got the stored answer. */
  repeated?: boolean;
};

/** A survey from before #78 (kinds interest, behaviour, hypothetical, attribute). */
export type LegacySurvey = SurveyBase & {
  legacy: true;
  question_kind: LegacySurveyKind;
  target: string | null;
  yes: number;
  share: number;
  by_zone: SurveyBucket[];
  by_age: SurveyBucket[];
  by_nse: SurveyBucket[];
  /** The market doesn't have the data point yet (BR-09): nobody says yes, staff research it. */
  gap: boolean;
};

/** A segment of a poll breakdown: personas of the sample in it, how many chose the option, and the %. */
export type PollSegment = { id: string; n: number; yes: number; pct: number };
export type PollDimension = "by_archetype" | "by_zone" | "by_age" | "by_nse";

export type PollOption = {
  index: number;
  text: string;
  /** Closed category the option was read as (config `survey_categories`). */
  category: string;
  interest: string | null;
  channel: string | null;
  /** Mom Test: a hypothetical option comes back inflated. */
  hypothetical: boolean;
  yes: number;
  pct: number;
} & Record<PollDimension, PollSegment[]>;

/** A survey with team-written options (FR-13, design §2.7). */
export type PollSurvey = SurveyBase & {
  legacy: false;
  question_kind: "poll";
  vertical: string;
  answer_mode: "single" | "multiple";
  options: PollOption[];
  /** Single answer only: personas that chose none of the options. */
  none: ({ text: string; yes: number; pct: number } & Record<PollDimension, PollSegment[]>) | null;
  archetypes: { id: string; label_es: string; n: number }[];
  classified_by: "llm" | "keywords";
  /** Per option, the share of yes kept for twin options; missing on results from before #190. */
  twin_rates?: (number | null)[];
  /** Poll engine version that computed it (3 since #193; missing before). */
  engine?: number;
  /** `GET /surveys` only: a fix of the engine changes its answer, so sending it again recalculates it. */
  recalculable?: boolean;
  gap: false;
};

/** `GET /surveys` item and `POST /surveys` response. */
export type Survey = LegacySurvey | PollSurvey;

/** `GET /surveys/options`: what the builder needs (OQ-08). */
export type SurveyOptions = {
  kinds: LegacySurveyKind[];
  interests: { id: string; label_es: string; vertical: string }[];
  answer_modes: ("single" | "multiple")[];
  options_min: number;
  options_max: number;
  option_max_chars: number;
  categories: { id: string; label_es: string; hypothetical: boolean }[];
  vertical: string | null;
  sample_size: number;
  cost_usd: number;
  cap_per_window: number;
  launch_window: number;
  used: number;
};

/** `GET /surveys/archetypes`: the characterisation card of each archetype of the team's vertical. */
export type ArchetypeCard = {
  id: string;
  label_es: string;
  description_es: string;
  share_pct: number;
  zone: string | null;
  age_band: string | null;
  nse: string | null;
  top_interests: { id: string; label_es: string; pct: number }[];
};
export type Archetypes = { vertical: string | null; archetypes: ArchetypeCard[] };


/** Resolved profile filters of an interview (FR-13): empty list / null = no filter. */
export type InterviewProfile = {
  zones: string[];
  age_min: number | null;
  age_max: number | null;
  nse: string[];
  interests: string[];
  /** Taken from the team's canvas. */
  icp: boolean;
};

export type InterviewQuestion = { id: string; kind: "interest" | "behaviour" | "hypothetical"; text_es: string };

/** `GET /interviews` item and `POST /interviews` response (spec 002 FR-13, OQ-07). */
export type Interview = {
  id: number;
  team_id: string;
  launch_window: number;
  profile: InterviewProfile;
  question_id: string;
  question_kind: InterviewQuestion["kind"];
  wording: string;
  created_at: string;
  /** Personas in the market that match the profile. */
  matched: number;
  sample_size: number;
  yes: number;
  share: number;
  answers: { persona_id: string; zone: string; age: number; nse: string; yes: boolean }[];
  /** Only on `POST`: the team already asked this, so it got the stored answer. */
  repeated?: boolean;
};

/** `GET /interviews/options`: what the picker needs. */
export type InterviewOptions = {
  questions: InterviewQuestion[];
  zones: string[];
  nse: { id: string; label_es: string }[];
  interests: { id: string; label_es: string; vertical: string }[];
  icp: InterviewProfile;
  profile_size: number;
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

/** Influencer approach (spec 002 FR-14): `GET /influencers/approaches/options`. */
export type ApproachOptions = {
  approaches: { id: string; label_es: string; price_factor: number }[];
  pitch_max_chars: number;
  /** Price of each approach per influencer, from the published formula (BR-06). */
  influencers: { id: string; prices: Record<string, number> }[];
};

/** One stored reply (`POST /influencers/approaches`, `GET /influencers/approaches`, `GET /influencers/deals`). */
export type ApproachReply = {
  id: number;
  influencer_id: string;
  approach: string;
  pitch_category: string;
  decision: "accept" | "counter" | "decline";
  /** The approach the reply is about: the team's, or the counter's. */
  offered_approach: string;
  price_factor: number | null;
  price_usd: number | null;
  wording: string;
  counter_of: number | null;
  created_at: string;
  repeated?: boolean;
};

/** `GET /gallery` (spec 006). Reactions are the fixed set drawn in `components/gallery-icons.tsx`. */
export type GalleryReaction = { id: string; label_es: string };
export type GalleryItem = {
  /** `post:<id>` or `pitch:<team>`. */
  key: string;
  kind: string;
  created_at: string;
  url?: string;
  caption?: string;
  has_deck?: boolean;
  video_url?: string | null;
  reactions: Record<string, number>;
  mine: string[];
};
export type GalleryTeam = {
  team: { id: string; name: string; vertical: string | null };
  pitch_line: string;
  items: GalleryItem[];
};
export type Gallery = { reactions: GalleryReaction[]; own_team_id: string | null; teams: GalleryTeam[] };
export type GalleryStatus = { open: boolean; can_view: boolean };
export type MyPitch = { published: boolean; pitch_line: string; video_url: string | null; has_deck: boolean };
