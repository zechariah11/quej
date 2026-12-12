import { WEEKDAY_LETTERS, day, parseDay, weekdayOf } from "../format";
import type { StripDay } from "../types";

const STATUS: Record<StripDay["status"], string> = {
  open: "open",
  session: "on",
  closed: "closed",
  out: "not running",
  unknown: "unknown",
};

/** Two weeks at a glance: when it's open, and which of those days fit your free time. */
export function Strip({ days }: { days: StripDay[] }) {
  return (
    <div className="strip" role="list" aria-label="Next 14 days">
      {days.map((d) => {
        const wd = weekdayOf(d.date);
        const ok = d.fits;
        const cls = d.status === "open" ? "o" : d.status === "session" ? "s" : d.status === "closed" ? "c" : d.status === "unknown" ? "q" : "";
        return (
          <div
            key={d.date}
            role="listitem"
            className={`strip-day ${wd >= 5 || d.holiday ? "weekend" : ""}`}
            aria-label={`${day(d.date)}: ${STATUS[d.status]}${ok ? ", fits your free time" : ""}${d.holiday ? `, ${d.holiday}` : ""}`}
            title={d.holiday ?? undefined}
          >
            <span aria-hidden="true">{WEEKDAY_LETTERS[wd]}</span>
            <b aria-hidden="true">{parseDay(d.date).getDate()}</b>
            <span className={`cell ${cls}`} aria-hidden="true" />
            <span className={`fits ${ok ? "on" : ""}`} aria-hidden="true" />
          </div>
        );
      })}
    </div>
  );
}

export function StripLegend() {
  return (
    <div className="legend" aria-hidden="true">
      <span>
        <i className="cell o" /> open
      </span>
      <span>
        <i className="cell c" /> closed
      </span>
      <span>
        <i className="fits on strip-dot" /> fits your free time
      </span>
    </div>
  );
}
