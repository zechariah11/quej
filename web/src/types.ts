export type Tier =
  | "last_call"
  | "soon"
  | "relaxed"
  | "fixed"
  | "conflict"
  | "impossible"
  | "unknown"
  | "later"
  | "someday"
  | "ended";

export type Lane = "music" | "art" | "photo" | "food" | "other";
export type ItemState = "inbox" | "active" | "pencilled" | "planned" | "visited" | "missed" | "dropped";

export interface Session {
  authenticated: boolean;
  setup_required: boolean;
  username: string | null;
  features: { ai: boolean; maps: boolean };
}

export interface IntervalJson {
  open: number;
  close: number;
  latest_start: number;
}

export interface Outlook {
  tier: Tier;
  chances: number | null;
  days_left: number | null;
  open_now: boolean;
  hours_confirmed: boolean;
  next_open: (IntervalJson & { date: string }) | null;
}

export interface ItemSummary {
  id: string;
  title: string;
  state: ItemState;
  desire: 1 | 2 | 3;
  review_reasons: string[];
  kind: string | null;
  category: string | null;
  lane: Lane;
  place: { name: string; area: string | null } | null;
  starts_on: string | null;
  ends_on: string | null;
  booking: { mode: string | null; opens_at: string | null } | null;
  thumb: string | null;
  outlook: Outlook;
  created_at: string;
}

export interface VenueCandidate {
  source: string;
  source_id: string;
  name: string;
  address: string | null;
  category: string | null;
  score: number;
}

export interface CaptureJson {
  id: string;
  created_at: string;
  channel: "web" | "shortcut";
  status: "queued" | "processing" | "done" | "failed";
  url: string | null;
  text: string | null;
  error: string | null;
  assets: string[];
  venue_candidates: VenueCandidate[];
  read_by: "ai" | "text" | null;
  evidence: { field: string; quote: string }[];
  intention_id: string | null;
}

export interface HoursJson {
  weekdays: number[];
  open: number;
  close: number;
  last_entry: number | null;
  break_start: number | null;
  break_end: number | null;
}

export interface FactJson {
  value: unknown;
  source: string;
  confidence: number;
  evidence: string | null;
  observed_at: string;
}

export interface StripDay {
  date: string;
  status: "out" | "closed" | "open" | "session" | "unknown";
  intervals: IntervalJson[];
  free: { start: number; end: number }[];
  /** A visit fits your free time that day (computed by the server, same rule as chances). */
  fits: boolean;
  holiday: string | null;
}

export interface ItemDetail extends ItemSummary {
  notes: string | null;
  moods: string[];
  photo_intent: boolean;
  place:
    | (ItemSummary["place"] & {
        id: string;
        category: string;
        address: string | null;
        lot_address: string | null;
        lat: number | null;
        lng: number | null;
        phone: string | null;
        ig_handle: string | null;
        matched: boolean;
      })
    | null;
  happening: {
    id: string;
    kind: string;
    title: string;
    starts_on: string | null;
    ends_on: string | null;
    booking: { mode?: string; platform?: string | null; opens_at?: string | null; quote?: string | null };
    price: { amount_krw?: number | null; is_free?: boolean | null; quote?: string | null };
    tags: string[];
    lineup: string[];
  } | null;
  sessions: { date: string; start: number; end: number | null; sold_out: boolean }[];
  schedule: {
    hours: HoursJson[];
    source: "event" | "place" | "typical";
    confirmed: boolean;
    closed_weekdays: number[];
    closed_dates: string[];
    holiday_policy: string;
    dwell: number;
  };
  strip: StripDay[];
  facts: Record<string, FactJson>;
  captures: CaptureJson[];
  maps: { kakao: string; naver: string } | null;
}

export interface Crate {
  today: string;
  now: number;
  processing: CaptureJson[];
  inbox: ItemSummary[];
  timed: ItemSummary[];
  someday: ItemSummary[];
}

export interface RibbonDay {
  date: string;
  weekday: number;
  holiday: string | null;
  free_minutes: number;
}

export interface Ribbon {
  today: string;
  days: RibbonDay[];
  rows: (ItemSummary & { cells: string })[];
}

export interface Block {
  weekday: number;
  start: number;
  end: number;
}

export interface TokenJson {
  id: string;
  name: string;
  prefix: string;
  scopes: string[];
  created_at: string;
  last_used_at: string | null;
}
