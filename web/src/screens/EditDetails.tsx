import { Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Sheet } from "../components/Sheet";
import { useToast } from "../components/Toast";
import { BOOKING_LABEL, KIND_LABEL, WEEKDAYS, fromTimeInput, toTimeInput } from "../format";
import { usePatchItem, useSaveDetails } from "../hooks";
import type { ItemDetail } from "../types";

interface HoursDraft {
  weekdays: number[];
  open: string;
  close: string;
  last_entry: string;
}

function DayChips({ value, onChange, label }: { value: number[]; onChange: (v: number[]) => void; label: string }) {
  return (
    <div className="day-chips" role="group" aria-label={label}>
      {WEEKDAYS.map((d, i) => {
        const on = value.includes(i);
        return (
          <button
            key={d}
            type="button"
            className="day-chip"
            aria-pressed={on}
            onClick={() => onChange(on ? value.filter((x) => x !== i) : [...value, i].sort())}
          >
            {d}
          </button>
        );
      })}
    </div>
  );
}

function draftFrom(item: ItemDetail): HoursDraft[] {
  if (item.schedule.source === "typical") return [];
  return item.schedule.hours.map((h) => ({
    weekdays: h.weekdays,
    open: toTimeInput(h.open),
    close: toTimeInput(h.close),
    last_entry: toTimeInput(h.last_entry),
  }));
}

export function EditDetails({ item, open, onClose }: { item: ItemDetail; open: boolean; onClose: () => void }) {
  const save = useSaveDetails(item.id);
  const patch = usePatchItem(item.id);
  const toast = useToast();
  const [title, setTitle] = useState(item.title);
  const [kind, setKind] = useState(item.kind ?? "");
  const [timeBoxed, setTimeBoxed] = useState(Boolean(item.happening));
  const [start, setStart] = useState(item.starts_on ?? "");
  const [end, setEnd] = useState(item.ends_on ?? "");
  const [hours, setHours] = useState<HoursDraft[]>(draftFrom(item));
  const [closed, setClosed] = useState<number[]>(item.schedule.source === "typical" ? [] : item.schedule.closed_weekdays);
  const [holidays, setHolidays] = useState(item.schedule.holiday_policy === "closed_on_holidays");
  const [booking, setBooking] = useState(item.happening?.booking.mode ?? "none");
  const [opensAt, setOpensAt] = useState(item.happening?.booking.opens_at?.slice(0, 16) ?? "");
  const [price, setPrice] = useState(item.happening?.price.amount_krw != null ? String(item.happening.price.amount_krw) : "");
  const [free, setFree] = useState(Boolean(item.happening?.price.is_free));
  const [venue, setVenue] = useState(item.place?.name ?? "");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setTitle(item.title);
    setKind(item.kind ?? "");
    setTimeBoxed(Boolean(item.happening));
    setStart(item.starts_on ?? "");
    setEnd(item.ends_on ?? "");
    setHours(draftFrom(item));
    setClosed(item.schedule.source === "typical" ? [] : item.schedule.closed_weekdays);
    setHolidays(item.schedule.holiday_policy === "closed_on_holidays");
    setBooking(item.happening?.booking.mode ?? "none");
    setOpensAt(item.happening?.booking.opens_at?.slice(0, 16) ?? "");
    setPrice(item.happening?.price.amount_krw != null ? String(item.happening.price.amount_krw) : "");
    setFree(Boolean(item.happening?.price.is_free));
    setVenue(item.place?.name ?? "");
    setError(null);
  }, [open, item]);

  async function submit() {
    setError(null);
    const body: Record<string, unknown> = {};
    if (timeBoxed) {
      if (kind && kind !== item.kind) body.kind = kind;
      if ((start || null) !== item.starts_on) body.starts_on = start || null;
      if ((end || null) !== item.ends_on) body.ends_on = end || null;
      if (start && end && end < start) return setError("The end date is before the start date.");
      if (booking !== (item.happening?.booking.mode ?? "none")) body.booking_mode = booking;
      const oa = opensAt || null;
      if (oa !== (item.happening?.booking.opens_at?.slice(0, 16) ?? null)) body.tickets_open_at = oa;
      const p = price.trim() === "" ? null : Number(price.replace(/[^\d]/g, ""));
      if (p !== (item.happening?.price.amount_krw ?? null)) body.price_krw = p;
      if (free !== Boolean(item.happening?.price.is_free)) body.is_free = free;
    }
    const parsed = [];
    for (const h of hours) {
      const o = fromTimeInput(h.open);
      const c = fromTimeInput(h.close);
      if (!h.weekdays.length || o == null || c == null) return setError("Each hours row needs days and both times.");
      const le = fromTimeInput(h.last_entry);
      parsed.push({ weekdays: h.weekdays, open: o, close: c, last_entry: le != null && le < o ? le + 1440 : le });
    }
    if (JSON.stringify(hours) !== JSON.stringify(draftFrom(item))) body.hours = parsed;
    if (JSON.stringify(closed) !== JSON.stringify(item.schedule.closed_weekdays)) body.closed_weekdays = closed;
    if (holidays !== (item.schedule.holiday_policy === "closed_on_holidays")) body.closed_on_holidays = holidays;
    if (venue.trim() && venue.trim() !== (item.place?.name ?? "")) body.venue_name = venue.trim();

    try {
      if (title.trim() && title.trim() !== item.title) await patch.mutateAsync({ title: title.trim() });
      if (Object.keys(body).length) await save.mutateAsync(body);
      toast("Saved");
      onClose();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const busy = save.isPending || patch.isPending;

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Edit details"
      action={
        <button type="submit" form="edit-form" className="btn btn-primary btn-sm" disabled={busy}>
          {busy ? "Saving…" : "Save"}
        </button>
      }
    >
      <form
        id="edit-form"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        {error ? (
          <p className="error" role="alert">
            {error}
          </p>
        ) : null}
        <label className="field">
          <span>Title</span>
          <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} required />
        </label>
        <label className="field">
          <span>Place name</span>
          <input
            className="input"
            value={venue}
            onChange={(e) => setVenue(e.target.value)}
            maxLength={200}
            placeholder="e.g. 바이닐앤플라스틱"
          />
        </label>

        <label className="switch">
          <span>
            <span className="label">Runs for a limited time</span>
            <span className="hint" style={{ display: "block" }}>
              Exhibitions, pop-ups, gigs. Off for places you can go any time.
            </span>
          </span>
          <input type="checkbox" checked={timeBoxed} onChange={(e) => setTimeBoxed(e.target.checked)} disabled={Boolean(item.happening)} />
        </label>

        {timeBoxed ? (
          <>
            <label className="field">
              <span>What is it?</span>
              <select className="select" value={kind} onChange={(e) => setKind(e.target.value)}>
                <option value="">Choose…</option>
                {Object.entries(KIND_LABEL).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <div className="time-pair" style={{ gridTemplateColumns: "1fr 1fr" }}>
              <label className="field">
                <span>Starts</span>
                <input className="input" type="date" value={start} onChange={(e) => setStart(e.target.value)} />
              </label>
              <label className="field">
                <span>Ends</span>
                <input className="input" type="date" value={end} min={start || undefined} onChange={(e) => setEnd(e.target.value)} />
              </label>
            </div>
          </>
        ) : null}

        <div className="field">
          <span className="label">Opening hours</span>
          {item.schedule.source === "typical" && !hours.length ? (
            <p className="hint">Not known — we're assuming typical hours. Add the real ones if you know them.</p>
          ) : null}
          {hours.map((h, i) => (
            <div className="hours-row" key={i}>
              <DayChips
                label={`Days for hours row ${i + 1}`}
                value={h.weekdays}
                onChange={(weekdays) => setHours((cur) => cur.map((x, j) => (j === i ? { ...x, weekdays } : x)))}
              />
              <div className="time-pair">
                <input
                  className="input"
                  type="time"
                  aria-label="Opens"
                  value={h.open}
                  onChange={(e) => setHours((cur) => cur.map((x, j) => (j === i ? { ...x, open: e.target.value } : x)))}
                />
                <span aria-hidden="true">–</span>
                <input
                  className="input"
                  type="time"
                  aria-label="Closes (past midnight is fine)"
                  value={h.close}
                  onChange={(e) => setHours((cur) => cur.map((x, j) => (j === i ? { ...x, close: e.target.value } : x)))}
                />
                <button
                  type="button"
                  className="icon-btn"
                  aria-label={`Remove hours row ${i + 1}`}
                  onClick={() => setHours((cur) => cur.filter((_, j) => j !== i))}
                >
                  <Trash2 size={18} />
                </button>
              </div>
              <label className="input-row">
                <span className="hint" style={{ flex: "none" }}>
                  Last entry
                </span>
                <input
                  className="input"
                  type="time"
                  value={h.last_entry}
                  onChange={(e) =>
                    setHours((cur) => cur.map((x, j) => (j === i ? { ...x, last_entry: e.target.value } : x)))
                  }
                />
              </label>
            </div>
          ))}
          <button
            type="button"
            className="btn btn-sm btn-quiet"
            onClick={() =>
              setHours((cur) => [
                ...cur,
                { weekdays: [0, 1, 2, 3, 4, 5, 6].filter((d) => !closed.includes(d)), open: "11:00", close: "20:00", last_entry: "" },
              ])
            }
          >
            <Plus size={16} aria-hidden="true" /> Add hours
          </button>
        </div>

        <div className="field">
          <span className="label">Closed on</span>
          <DayChips label="Closed weekdays" value={closed} onChange={setClosed} />
        </div>
        <label className="switch">
          <span className="label">Closed on public holidays</span>
          <input type="checkbox" checked={holidays} onChange={(e) => setHolidays(e.target.checked)} />
        </label>

        {timeBoxed ? (
          <>
            <label className="field">
              <span>Booking</span>
              <select className="select" value={booking} onChange={(e) => setBooking(e.target.value)}>
                {Object.entries(BOOKING_LABEL).map(([k, label]) => (
                  <option key={k} value={k}>
                    {k === "none" ? "No booking / not sure" : label}
                  </option>
                ))}
              </select>
            </label>
            {booking === "ticketed" || booking.startsWith("reservation") ? (
              <label className="field">
                <span>Tickets or booking open</span>
                <input className="input" type="datetime-local" value={opensAt} onChange={(e) => setOpensAt(e.target.value)} />
              </label>
            ) : null}
            <div className="time-pair" style={{ gridTemplateColumns: "1fr auto" }}>
              <label className="field">
                <span>Price (₩)</span>
                <input
                  className="input mono"
                  inputMode="numeric"
                  value={price}
                  onChange={(e) => setPrice(e.target.value.replace(/[^\d]/g, ""))}
                  disabled={free}
                  placeholder="15000"
                />
              </label>
              <label className="switch">
                <span className="label">Free</span>
                <input type="checkbox" checked={free} onChange={(e) => setFree(e.target.checked)} />
              </label>
            </div>
          </>
        ) : null}
      </form>
    </Sheet>
  );
}
