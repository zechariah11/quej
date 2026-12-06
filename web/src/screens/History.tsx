import { ItemCard } from "../components/ItemCard";
import { PageLoading } from "../components/Spinner";
import { useHistory } from "../hooks";
import type { ItemSummary } from "../types";

const LABEL: Record<string, string> = { visited: "Been there", missed: "Missed", dropped: "Not interested" };

export function HistoryScreen({ today }: { today: string }) {
  const { data, isLoading } = useHistory();
  const groups = new Map<string, ItemSummary[]>();
  for (const it of data ?? []) groups.set(it.state, [...(groups.get(it.state) ?? []), it]);
  return (
    <div>
      <header className="page-head">
        <div>
          <h1 className="page-title">Been & gone</h1>
          <p className="page-sub">Visited, missed, and passed on.</p>
        </div>
      </header>
      {isLoading ? <PageLoading /> : null}
      {data && !data.length ? (
        <div className="empty">
          <h2>Nothing yet</h2>
          <p>Things you visit, skip, or miss end up here.</p>
        </div>
      ) : null}
      {["visited", "missed", "dropped"].map((state) => {
        const items = groups.get(state);
        if (!items?.length) return null;
        return (
          <section className="section" key={state} aria-label={LABEL[state]}>
            <div className="section-head">
              <h2 className="section-title">{LABEL[state]}</h2>
              <span className="count">{items.length}</span>
            </div>
            <ul className="card-list">
              {items.map((it) => (
                <ItemCard key={it.id} item={it} today={today} />
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
