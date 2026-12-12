import { useMutation } from "@tanstack/react-query";
import { ArrowLeft, Check, ExternalLink, MapPin, Pencil, Phone, Trash2, X } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, assetUrl } from "../api";
import { LaneIcon } from "../components/icons";
import { PageLoading } from "../components/Spinner";
import { Strip, StripLegend } from "../components/Strip";
import { useToast } from "../components/Toast";
import {
  BOOKING_LABEL,
  CATEGORY_LABEL,
  day,
  hhmm,
  kindLabel,
  plural,
  relativeDay,
  relativeDayInline,
  shortDay,
  weekdayList,
  WEEKDAYS_LONG,
  won,
} from "../format";
import { useItem, usePatchItem, useRefreshItems } from "../hooks";
import type { FactJson, ItemDetail } from "../types";
import { EditDetails } from "./EditDetails";

// ---- confidence marks -------------------------------------------------------------------------

function level(f: FactJson | undefined, fallback: "sure" | "maybe" | "guess" = "guess") {
  if (!f) return fallback;
  if (f.source === "user" || f.confidence >= 0.9) return "sure";
  if (f.confidence >= 0.7) return "maybe";
  return "guess";
}

const MARK = { sure: "✓", maybe: "~", guess: "?" } as const;
const MARK_TEXT = {
  sure: "Confirmed",
  maybe: "Probably right",
  guess: "A guess — please check",
} as const;

function Fact({
  label,
  children,
  fact,
  fallback,
}: {
  label: string;
  children: ReactNode;
  fact?: FactJson;
  fallback?: "sure" | "maybe" | "guess";
}) {
  const [open, setOpen] = useState(false);
  const lv = level(fact, fallback);
  const where = fact?.source === "user" ? "You set this." : fact?.evidence ? null : "No source text for this.";
  return (
    <div className="fact">
      <dt>{label}</dt>
      <dd>{children}</dd>
      <button
        type="button"
        className={`conf ${lv}`}
        aria-expanded={open}
        aria-label={`${MARK_TEXT[lv]}. Show where this came from`}
        onClick={() => setOpen((o) => !o)}
      >
        {MARK[lv]}
      </button>
      {open ? (
        <p className="fact-quote">
          <strong>{MARK_TEXT[lv]}.</strong> {where ?? <>From the post: “{fact?.evidence}”</>}
        </p>
      ) : null}
    </div>
  );
}

// ---- verdict ----------------------------------------------------------------------------------

function verdict(item: ItemDetail, today: string): { head: string; why: string; hot?: boolean } {
  const o = item.outlook;
  const ends = item.ends_on ? day(item.ends_on) : null;
  switch (o.tier) {
    case "last_call":
      return {
        head: "Last chance",
        why: `Only one of your free slots overlaps its open hours before it ends${ends ? ` on ${ends}` : ""}.`,
        hot: true,
      };
    case "soon":
      return {
        head: `${plural(o.chances ?? 0, "chance")} left`,
        why: `${o.chances} of your free slots overlap its open hours before it ends${ends ? ` on ${ends}` : ""}.`,
      };
    case "relaxed":
      return { head: `${plural(o.chances ?? 0, "chance")} ahead`, why: `No rush${ends ? ` — it runs until ${ends}` : ""}.` };
    case "impossible":
      return {
        head: "Doesn't fit your week",
        why: `Its hours never overlap your usual free time${ends ? ` before ${ends}` : ""}. Take time off for it, or widen your free time in Settings.`,
        hot: true,
      };
    case "fixed":
      if (o.open_now && o.next_open) return { head: "On now", why: `Until ${hhmm(o.next_open.close)}.` };
      return {
        head: o.next_open ? `${relativeDay(o.next_open.date, today)}, ${hhmm(o.next_open.latest_start)}` : "Set time",
        why: "It happens at a set time, and that fits your free time.",
      };
    case "conflict":
      return {
        head: o.next_open ? `${relativeDay(o.next_open.date, today)}, ${hhmm(o.next_open.latest_start)}` : "Set time",
        why: "It's at a set time outside your usual free time.",
        hot: true,
      };
    case "unknown":
      return { head: "Dates unknown", why: "Add the dates and we'll count your chances." };
    case "later":
      return { head: item.starts_on ? `Starts ${day(item.starts_on)}` : "Later", why: "It moves up your crate as it gets close." };
    case "ended":
      return { head: ends ? `Ended ${ends}` : "Ended", why: "It's over. It'll move to Been & gone." };
    case "someday":
      if (o.open_now && o.next_open) return { head: "Open now", why: `Until ${hhmm(o.next_open.close)} today.` };
      return { head: "Whenever you like", why: "No end date. It'll be here when you're nearby." };
  }
}

function hoursText(item: ItemDetail): { lines: string[]; sub?: string } {
  const s = item.schedule;
  const lines = s.hours.map((h) => {
    const brk = h.break_start != null && h.break_end != null ? ` (break ${hhmm(h.break_start)}–${hhmm(h.break_end)})` : "";
    const le = h.last_entry != null ? ` · last entry ${hhmm(h.last_entry)}` : "";
    return `${weekdayList(h.weekdays)} ${hhmm(h.open)}–${hhmm(h.close)}${brk}${le}`;
  });
  if (s.source === "typical") {
    const what = item.kind ? kindLabel(item).toLowerCase() : (CATEGORY_LABEL[item.category ?? "other"] ?? "place").toLowerCase();
    return { lines: lines.map((l) => `~ ${l}`), sub: `Typical for a ${what} — not confirmed` };
  }
  return { lines, sub: s.source === "place" && item.happening ? "The venue's hours" : undefined };
}

function closedText(item: ItemDetail): string | null {
  const s = item.schedule;
  const parts: string[] = [];
  if (s.closed_weekdays.length === 7) parts.push("Every day");
  else if (s.closed_weekdays.length) parts.push(s.closed_weekdays.map((d) => `${WEEKDAYS_LONG[d]}s`).join(", "));
  if (s.holiday_policy === "closed_on_holidays") parts.push("public holidays");
  if (s.holiday_policy === "shift_weekday_closure") parts.push("(open on holidays, closed the next weekday)");
  if (s.closed_dates.length) parts.push(s.closed_dates.map(shortDay).join(", "));
  return parts.length ? parts.join(", ") : null;
}

// ---- review -----------------------------------------------------------------------------------

function Review({ item, onEdit }: { item: ItemDetail; onEdit: () => void }) {
  const refresh = useRefreshItems();
  const patch = usePatchItem(item.id);
  const capture = item.captures.find((c) => c.venue_candidates.length) ?? item.captures[0];
  const pick = useMutation({
    mutationFn: (sourceId: string | null) => api.post(`/api/captures/${capture?.id}/venue`, { source_id: sourceId }),
    onSuccess: () => refresh(item.id),
  });
  const r = new Set(item.review_reasons);
  if (!r.size) return null;
  return (
    <section className="review" aria-label="Needs a look">
      {r.has("choose_venue") && capture ? (
        <>
          <h3>Which place is it?</h3>
          <p>A few places match the name in the post.</p>
          {capture.venue_candidates.slice(0, 4).map((c) => (
            <button
              key={c.source_id}
              type="button"
              className="candidate"
              onClick={() => pick.mutate(c.source_id)}
              disabled={pick.isPending}
            >
              <span>
                {c.name}
                <small>{[c.address, c.category?.split(">").pop()?.trim()].filter(Boolean).join(" · ")}</small>
              </span>
              <MapPin size={18} aria-hidden="true" />
            </button>
          ))}
          <button type="button" className="btn btn-sm btn-quiet" onClick={() => pick.mutate(null)} disabled={pick.isPending}>
            None of these
          </button>
        </>
      ) : (
        <>
          <h3>Check a couple of things</h3>
          <p>
            {r.has("unread_images")
              ? "We saved the screenshot but couldn't read it automatically. Add the dates and hours, or confirm if they're already right."
              : r.has("dates_unknown")
                ? "We couldn't find the dates. Add them so we can count your chances."
                : r.has("check_dates")
                  ? "The dates were hard to read. Make sure they're right."
                  : "Some details are missing."}
          </p>
          <div className="input-row">
            <button type="button" className="btn btn-sm btn-primary" onClick={onEdit}>
              <Pencil size={16} aria-hidden="true" /> Add details
            </button>
            <button type="button" className="btn btn-sm" onClick={() => patch.mutate({ confirm: true })}>
              <Check size={16} aria-hidden="true" /> Looks right
            </button>
          </div>
        </>
      )}
    </section>
  );
}

// ---- screen -----------------------------------------------------------------------------------

const DESIRE = [
  [1, "Curious"],
  [2, "Want to"],
  [3, "Must go"],
] as const;

export function ItemScreen({ id, today, inSplit }: { id: string; today: string; inSplit?: boolean }) {
  const { data: item, isLoading, error } = useItem(id);
  const patch = usePatchItem(id);
  const refresh = useRefreshItems();
  const navigate = useNavigate();
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [notes, setNotes] = useState("");

  useEffect(() => setNotes(item?.notes ?? ""), [item?.id, item?.notes]);

  const remove = useMutation({
    mutationFn: () => api.del(`/api/intentions/${id}`),
    onSuccess: () => {
      refresh();
      toast("Deleted");
      navigate("/", { replace: true });
    },
  });

  if (isLoading) return <PageLoading />;
  if (error || !item)
    return (
      <div className="empty">
        <h2>Not found</h2>
        <p>{error?.message ?? "This item doesn't exist."}</p>
        <Link className="btn" to="/">
          Back to crate
        </Link>
      </div>
    );

  const v = verdict(item, today);
  const h = hoursText(item);
  const closed = closedText(item);
  const images = item.captures.flatMap((c) => c.assets);
  const source = item.captures.find((c) => c.url)?.url;
  const price = item.happening?.price;
  const booking = item.happening?.booking;
  const done = ["visited", "dropped", "missed"].includes(item.state);
  const o = item.outlook;

  const decide = (state: string, message: string) =>
    patch.mutate(
      { state },
      {
        onSuccess: () => {
          toast(message);
          if (!inSplit) navigate("/", { replace: true });
        },
      },
    );

  return (
    <article className={`lane-${item.lane}`} aria-labelledby="item-title">
      <div className="detail-top">
        {!inSplit ? (
          <button type="button" className="icon-btn" onClick={() => (history.length > 1 ? navigate(-1) : navigate("/"))} aria-label="Back">
            <ArrowLeft size={24} />
          </button>
        ) : (
          <Link className="icon-btn" to="/" aria-label="Close">
            <X size={22} />
          </Link>
        )}
        <button type="button" className="btn btn-sm btn-quiet" onClick={() => setEditing(true)}>
          <Pencil size={16} aria-hidden="true" /> Edit
        </button>
      </div>

      <div className="detail-kicker">
        <LaneIcon lane={item.lane} category={item.category} size={16} />
        {kindLabel(item)}
        {item.state !== "active" && item.state !== "inbox" ? <span className="chip">{item.state}</span> : null}
      </div>
      <h1 id="item-title" className="detail-title">
        {item.title}
      </h1>
      {item.place && item.place.name !== item.title ? (
        <p className="detail-place">{[item.place.name, item.place.area].filter(Boolean).join(" · ")}</p>
      ) : item.place?.area ? (
        <p className="detail-place">{item.place.area}</p>
      ) : null}

      {images.length ? (
        <div className="gallery">
          {images.map((a, i) => (
            <a key={a} href={assetUrl(a, "full")} target="_blank" rel="noopener" aria-label={`Open screenshot ${i + 1}`}>
              <img src={assetUrl(a)} alt="" loading="lazy" />
            </a>
          ))}
        </div>
      ) : null}

      <Review item={item} onEdit={() => setEditing(true)} />

      <section className="panel" aria-labelledby="when-title">
        <h3 id="when-title">When you can go</h3>
        <p className={`verdict ${v.hot ? "hot" : ""}`}>{v.head}</p>
        <p className="verdict-why">{v.why}</p>
        {o.next_open && o.tier !== "fixed" && o.tier !== "conflict" ? (
          <p className="verdict-why">
            {o.open_now ? "Open now" : `Next open ${relativeDayInline(o.next_open.date, today)}`} ·{" "}
            <span className="mono">
              {hhmm(o.next_open.open)}–{hhmm(o.next_open.close)}
            </span>
            {o.next_open.latest_start < o.next_open.close ? (
              <>
                {" "}
                · arrive by <span className="mono">{hhmm(o.next_open.latest_start)}</span>
              </>
            ) : null}
            {!o.hours_confirmed ? " (hours not confirmed)" : ""}
          </p>
        ) : null}
        <Strip days={item.strip} />
        <StripLegend />
      </section>

      <section className="panel" aria-labelledby="details-title">
        <h3 id="details-title">Details</h3>
        <dl className="facts">
          {item.happening ? (
            <Fact label="Dates" fact={item.facts.dates}>
              {item.starts_on || item.ends_on ? (
                <span className="mono">
                  {item.starts_on ? shortDay(item.starts_on) : "…"} – {item.ends_on ? shortDay(item.ends_on) : "…"}
                </span>
              ) : (
                <span className="muted">Not known</span>
              )}
            </Fact>
          ) : null}
          {item.sessions.length ? (
            <Fact label="Shows" fact={item.facts.dates} fallback="maybe">
              {item.sessions.map((s) => (
                <span key={`${s.date}-${s.start}`} className="sub mono">
                  {day(s.date)} {hhmm(s.start)}
                  {s.end ? `–${hhmm(s.end)}` : ""}
                  {s.sold_out ? " · sold out" : ""}
                </span>
              ))}
            </Fact>
          ) : null}
          <Fact label="Hours" fact={item.schedule.source === "typical" ? undefined : item.facts.hours} fallback={item.schedule.source === "typical" ? "guess" : "maybe"}>
            {h.lines.map((l) => (
              <span key={l} className="mono block">
                {l}
              </span>
            ))}
            {h.sub ? <span className="sub">{h.sub}</span> : null}
          </Fact>
          {closed ? (
            <Fact label="Closed" fact={item.facts.closed} fallback="maybe">
              {closed}
            </Fact>
          ) : null}
          {booking && booking.mode && booking.mode !== "none" ? (
            <Fact label="Booking" fact={item.facts.booking} fallback="maybe">
              {BOOKING_LABEL[booking.mode] ?? booking.mode}
              {booking.platform ? ` · ${booking.platform}` : ""}
              {booking.opens_at ? (
                <span className="sub">
                  Opens {day(booking.opens_at.slice(0, 10))} {booking.opens_at.slice(11, 16)}
                </span>
              ) : null}
            </Fact>
          ) : null}
          {price && (price.is_free || price.amount_krw != null) ? (
            <Fact label="Price" fact={item.facts.price} fallback="maybe">
              {price.is_free ? "Free" : won(price.amount_krw ?? 0)}
            </Fact>
          ) : null}
          {item.place ? (
            <Fact label="Place" fact={item.facts.venue} fallback={item.place.matched ? "sure" : "maybe"}>
              {item.place.name}
              {item.place.address ? <span className="sub">{item.place.address}</span> : null}
              {!item.place.matched ? <span className="sub">Not matched to a map place</span> : null}
            </Fact>
          ) : null}
          {item.happening?.lineup.length ? (
            <Fact label="Lineup" fallback="maybe">
              {item.happening.lineup.join(", ")}
            </Fact>
          ) : null}
        </dl>
        {item.maps || item.place?.phone || source ? (
          <div className="links">
            {item.maps ? (
              <>
                <a className="btn btn-sm" href={item.maps.kakao} target="_blank" rel="noopener noreferrer">
                  <MapPin size={16} aria-hidden="true" /> Kakao Map
                </a>
                <a className="btn btn-sm" href={item.maps.naver} target="_blank" rel="noopener noreferrer">
                  <MapPin size={16} aria-hidden="true" /> Naver Map
                </a>
              </>
            ) : null}
            {item.place?.phone ? (
              <a className="btn btn-sm" href={`tel:${item.place.phone.replace(/[^\d+]/g, "")}`}>
                <Phone size={16} aria-hidden="true" /> Call
              </a>
            ) : null}
            {source ? (
              <a className="btn btn-sm" href={source} target="_blank" rel="noopener noreferrer">
                <ExternalLink size={16} aria-hidden="true" /> Original post
              </a>
            ) : null}
          </div>
        ) : null}
        {item.happening?.tags.length ? (
          <div className="chips">
            {item.happening.tags.map((t) => (
              <span key={t} className="chip">
                #{t}
              </span>
            ))}
          </div>
        ) : null}
      </section>

      <section className="panel" aria-labelledby="you-title">
        <h3 id="you-title">For you</h3>
        <div className="segmented" role="group" aria-label="How much you want to go">
          {DESIRE.map(([n, label]) => (
            <button key={n} type="button" aria-pressed={item.desire === n} onClick={() => patch.mutate({ desire: n })}>
              {label}
            </button>
          ))}
        </div>
        <label className="field" style={{ marginTop: 14, marginBottom: 0 }}>
          <span>Notes</span>
          <textarea
            className="textarea"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            onBlur={() => {
              if (notes !== (item.notes ?? "")) patch.mutate({ notes });
            }}
            placeholder="Who to go with, what to order, the photo you want…"
            maxLength={4000}
            rows={3}
          />
        </label>
      </section>

      <div className="actions">
        {!done ? (
          <>
            <button type="button" className="btn btn-primary" onClick={() => decide("visited", "Marked as visited")}>
              <Check size={18} aria-hidden="true" /> Been there
            </button>
            <button type="button" className="btn" onClick={() => decide("dropped", "Moved out of your crate")}>
              <X size={18} aria-hidden="true" /> Not interested
            </button>
          </>
        ) : (
          <button type="button" className="btn wide" onClick={() => patch.mutate({ state: "active" })}>
            Put back in crate
          </button>
        )}
        <button
          type="button"
          className="btn btn-quiet btn-danger wide"
          onClick={() => {
            if (window.confirm("Delete this and its screenshots? This can't be undone.")) remove.mutate();
          }}
        >
          <Trash2 size={18} aria-hidden="true" /> Delete
        </button>
      </div>

      <EditDetails item={item} open={editing} onClose={() => setEditing(false)} />
    </article>
  );
}
