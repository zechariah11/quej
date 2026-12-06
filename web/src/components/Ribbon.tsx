import { useNavigate } from "react-router";
import { WEEKDAY_LETTERS, day, parseDay, urgencyLine } from "../format";
import type { Ribbon as RibbonData } from "../types";

const CELL_CLASS: Record<string, string> = { o: "o", s: "s", c: "c", "?": "q", "-": "" };
const CELL_LABEL: Record<string, string> = { o: "open", s: "on", c: "closed", "?": "unknown", "-": "" };

/** Every time-boxed item on one calendar: see what overlaps, and what ends first. */
export function Ribbon({ data }: { data: RibbonData }) {
  const navigate = useNavigate();
  return (
    <div className="ribbon">
      <div className="ribbon-grid">
        <div className="ribbon-days" aria-hidden="true">
          {data.days.map((d) => {
            const date = parseDay(d.date);
            return (
              <div
                key={d.date}
                className={`ribbon-day ${d.weekday >= 5 ? "weekend" : ""} ${d.holiday ? "holiday" : ""} ${d.date === data.today ? "today" : ""}`}
                title={d.holiday ?? undefined}
              >
                <span>{date.getDate() === 1 ? date.toLocaleString("en", { month: "short" }) : WEEKDAY_LETTERS[d.weekday]}</span>
                <b>{date.getDate()}</b>
                <i className={`free ${d.free_minutes >= 360 ? "on" : ""}`} />
              </div>
            );
          })}
        </div>
        {data.rows.map((row) => {
          const open = [...row.cells].map((c, i) => (c === "o" || c === "s" ? data.days[i]?.date : null)).filter(Boolean) as string[];
          const summary = open.length ? `open ${open.length} of the next ${data.days.length} days` : "not open in this range";
          const lastIdx = row.ends_on ? data.days.findIndex((d) => d.date === row.ends_on) : -1;
          return (
            <button
              type="button"
              key={row.id}
              className={`ribbon-row lane-${row.lane}`}
              onClick={() => navigate(`/item/${row.id}`)}
              aria-label={`${row.title}: ${urgencyLine(row.outlook, row, data.today)}, ${summary}`}
            >
              <span className="ribbon-label">
                <span>{row.title}</span>
                <small>{urgencyLine(row.outlook, row, data.today)}</small>
              </span>
              <span className="ribbon-cells" aria-hidden="true">
                {[...row.cells].map((c, i) => (
                  <i
                    key={i}
                    className={`cell ${CELL_CLASS[c] ?? ""} ${i === lastIdx ? "end" : ""}`}
                    title={data.days[i] ? `${day(data.days[i].date)} ${CELL_LABEL[c] ?? ""}` : undefined}
                  />
                ))}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function RibbonLegend() {
  return (
    <div className="legend" aria-hidden="true">
      <span>
        <i className="cell o" /> open
      </span>
      <span>
        <i className="cell s" /> show time
      </span>
      <span>
        <i className="cell c" /> closed
      </span>
      <span>
        <i className="cell end" /> last day
      </span>
      <span>
        <i className="free-dot" /> free day
      </span>
    </div>
  );
}
