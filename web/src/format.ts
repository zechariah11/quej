import type { ItemSummary, Outlook } from "./types";

export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
export const WEEKDAYS_LONG = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
export const WEEKDAY_LETTERS = ["M", "T", "W", "T", "F", "S", "S"];

const pad = (n: number) => String(n).padStart(2, "0");

/** Minutes since local midnight → "19:30"; past midnight keeps a "+1" marker. */
export function hhmm(min: number): string {
  const day = Math.floor(min / 1440);
  const m = min % 1440;
  return `${pad(Math.floor(m / 60))}:${pad(m % 60)}${day > 0 ? "⁺¹" : ""}`;
}

export function toTimeInput(min: number | null | undefined): string {
  if (min == null) return "";
  const m = min % 1440;
  return `${pad(Math.floor(m / 60))}:${pad(m % 60)}`;
}

export function fromTimeInput(v: string): number | null {
  const m = /^(\d{1,2}):(\d{2})$/.exec(v);
  if (!m) return null;
  return Number(m[1]) * 60 + Number(m[2]);
}

/** "2026-12-12" → a Date at local noon (avoids DST/UTC edge flips). */
export function parseDay(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y ?? 1970, (m ?? 1) - 1, d ?? 1, 12);
}

/** Monday = 0, like the server. */
export function weekdayOf(iso: string): number {
  return (parseDay(iso).getDay() + 6) % 7;
}

const dayFmt = new Intl.DateTimeFormat("en", { weekday: "short", month: "short", day: "numeric" });
const shortFmt = new Intl.DateTimeFormat("en", { month: "short", day: "numeric" });

export function day(iso: string): string {
  return dayFmt.format(parseDay(iso));
}

export function shortDay(iso: string): string {
  return shortFmt.format(parseDay(iso));
}

export function relativeDay(iso: string, today: string): string {
  const diff = Math.round((parseDay(iso).getTime() - parseDay(today).getTime()) / 86_400_000);
  if (diff === 0) return "Today";
  if (diff === 1) return "Tomorrow";
  if (diff > 1 && diff < 7) return WEEKDAYS[weekdayOf(iso)] ?? day(iso);
  return day(iso);
}

/** relativeDay for the middle of a sentence: "opens today", "opens Sat". */
export function relativeDayInline(iso: string, today: string): string {
  const r = relativeDay(iso, today);
  return r === "Today" || r === "Tomorrow" ? r.toLowerCase() : r;
}

export function dday(daysLeft: number | null): string | null {
  if (daysLeft == null || daysLeft < 0) return null;
  return daysLeft === 0 ? "D-day" : `D-${daysLeft}`;
}

export function weekdayList(days: number[]): string {
  const s = [...days].sort((a, b) => a - b);
  if (s.length === 7) return "Every day";
  // Collapse runs: Tue–Sun
  const runs: string[] = [];
  let i = 0;
  while (i < s.length) {
    let j = i;
    while (j + 1 < s.length && s[j + 1] === (s[j] ?? 0) + 1) j++;
    const a = WEEKDAYS[s[i] ?? 0];
    const b = WEEKDAYS[s[j] ?? 0];
    runs.push(j - i >= 2 ? `${a}–${b}` : j > i ? `${a}, ${b}` : `${a}`);
    i = j + 1;
  }
  return runs.join(", ");
}

export function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

/** The one line under a card's title that says what to do about time. */
export function urgencyLine(o: Outlook, item: Pick<ItemSummary, "ends_on" | "starts_on">, today: string): string {
  const ends = item.ends_on ? ` · ends ${relativeDay(item.ends_on, today)}` : "";
  switch (o.tier) {
    case "last_call":
      return `Last chance${ends}`;
    case "soon":
      return `${plural(o.chances ?? 0, "chance")} left${ends}`;
    case "relaxed":
      return `Plenty of time${ends}`;
    case "impossible":
      return `Doesn't fit your free time${ends}`;
    case "fixed":
      if (o.open_now && o.next_open) return `On now · until ${hhmm(o.next_open.close)}`;
      return o.next_open ? `${relativeDay(o.next_open.date, today)} · ${hhmm(o.next_open.latest_start)}` : "Fixed time";
    case "conflict":
      if (o.open_now && o.next_open) return `On now · until ${hhmm(o.next_open.close)}`;
      return o.next_open
        ? `${relativeDay(o.next_open.date, today)} · ${hhmm(o.next_open.latest_start)} — clashes with your time`
        : "Clashes with your free time";
    case "later":
      return item.starts_on ? `Starts ${day(item.starts_on)}` : "Later";
    case "unknown":
      return "Dates not known yet";
    case "ended":
      return item.ends_on ? `Ended ${day(item.ends_on)}` : "Ended";
    case "someday":
      if (o.open_now && o.next_open) return `Open now · until ${hhmm(o.next_open.close)}`;
      if (o.next_open) return `Opens ${relativeDayInline(o.next_open.date, today)} ${hhmm(o.next_open.open)}`;
      return "Hours unknown";
  }
}

export const REASON_TEXT: Record<string, string> = {
  choose_venue: "Pick the right place",
  dates_unknown: "Dates missing",
  check_dates: "Check the dates",
  needs_details: "Add a few details",
  unread_images: "Screenshot not read",
};

export const KIND_LABEL: Record<string, string> = {
  exhibition: "Exhibition",
  popup: "Pop-up",
  gig: "Gig",
  dj_set: "DJ set",
  listening_session: "Listening session",
  festival: "Festival",
  market: "Market",
  fan_event: "Fan event",
  seasonal: "Seasonal",
  other: "Event",
};

export const CATEGORY_LABEL: Record<string, string> = {
  lp_bar: "LP bar",
  jazz_bar: "Jazz bar",
  record_store: "Record store",
  gallery: "Gallery",
  museum: "Museum",
  cafe: "Café",
  bar: "Bar",
  restaurant: "Restaurant",
  bookstore: "Bookstore",
  shop: "Shop",
  photo_spot: "Photo spot",
  venue: "Venue",
  other: "Place",
};

export const BOOKING_LABEL: Record<string, string> = {
  none: "No booking info",
  walk_in: "Walk-in",
  walk_in_queue: "Walk-in, expect a queue",
  first_come: "First come, first served",
  reservation_recommended: "Booking recommended",
  reservation_required: "Booking required",
  reservation_or_queue: "Book or queue on site",
  ticketed: "Tickets",
};

export function kindLabel(item: Pick<ItemSummary, "kind" | "category">): string {
  if (item.kind) return KIND_LABEL[item.kind] ?? "Event";
  if (item.category) return CATEGORY_LABEL[item.category] ?? "Place";
  return "Saved";
}

export function won(n: number): string {
  return `₩${n.toLocaleString("en")}`;
}
