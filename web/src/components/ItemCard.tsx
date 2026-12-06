import { Link } from "react-router";
import { assetUrl } from "../api";
import { dday, kindLabel, REASON_TEXT, urgencyLine } from "../format";
import type { ItemSummary } from "../types";
import { LaneIcon } from "./icons";

const HOT = new Set(["last_call", "conflict"]);
const WARM = new Set(["soon", "fixed"]);

export function ItemCard({ item, today, current }: { item: ItemSummary; today: string; current?: boolean }) {
  const o = item.outlook;
  const line = urgencyLine(o, item, today);
  const tone = HOT.has(o.tier) ? "hot" : WARM.has(o.tier) ? "warm" : "";
  const d = item.ends_on && o.tier !== "someday" ? dday(o.days_left) : null;
  const place = item.place ? [item.place.name, item.place.area].filter(Boolean).join(" · ") : null;
  return (
    <li>
      <Link
        to={`/item/${item.id}`}
        className={`card lane-${item.lane}`}
        aria-current={current ? "true" : undefined}
        aria-label={`${item.title}. ${line}`}
      >
        {item.thumb ? (
          <img className="thumb" src={assetUrl(item.thumb)} alt="" loading="lazy" decoding="async" />
        ) : (
          <span className="thumb thumb-empty">
            <LaneIcon lane={item.lane} category={item.category} />
          </span>
        )}
        <div className="card-body">
          <div className="card-kicker">
            <span>{kindLabel(item)}</span>
            {place && item.place?.name !== item.title ? <span className="place">{place}</span> : null}
          </div>
          <p className="card-title">{item.title}</p>
          <p className={`card-line ${tone}`}>
            {line}
            {!o.hours_confirmed && !["unknown", "fixed", "conflict", "ended"].includes(o.tier) ? " · hours ~" : ""}
          </p>
          {item.review_reasons.length ? (
            <div className="chips">
              {item.review_reasons.map((r) => (
                <span key={r} className="chip warn">
                  {REASON_TEXT[r] ?? r}
                </span>
              ))}
            </div>
          ) : null}
        </div>
        <div className="card-aside" aria-hidden="true">
          {d ? <span className={`dday ${o.tier === "last_call" || (o.days_left ?? 99) <= 3 ? "hot" : ""}`}>{d}</span> : null}
          <span className="desire">
            {[1, 2, 3].map((n) => (
              <i key={n} className={n <= item.desire ? "on" : ""} />
            ))}
          </span>
        </div>
      </Link>
    </li>
  );
}
