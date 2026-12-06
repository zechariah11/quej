import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, RotateCw } from "lucide-react";
import { Link, useSearchParams } from "react-router";
import { api, assetUrl } from "../api";
import { ItemCard } from "../components/ItemCard";
import { Ribbon, RibbonLegend } from "../components/Ribbon";
import { PageLoading, Spinner } from "../components/Spinner";
import { day } from "../format";
import { keys, useCrate, useRibbon } from "../hooks";
import type { CaptureJson, ItemSummary, Tier } from "../types";

type View = "last" | "ribbon" | "someday";

const GROUPS: { title: string; tiers: Tier[]; hot?: boolean }[] = [
  { title: "Last call", tiers: ["last_call"], hot: true },
  { title: "Soon", tiers: ["soon", "fixed"] },
  { title: "Doesn't fit your free time", tiers: ["impossible", "conflict"] },
  { title: "Plenty of time", tiers: ["relaxed"] },
  { title: "Dates unknown", tiers: ["unknown"] },
  { title: "Coming later", tiers: ["later"] },
  { title: "Just ended", tiers: ["ended"] },
];

function Reading({ cap }: { cap: CaptureJson }) {
  const qc = useQueryClient();
  const retry = useMutation({
    mutationFn: () => api.post(`/api/captures/${cap.id}/retry`),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.crate }),
  });
  const label = cap.text?.split("\n")[0] || cap.url || (cap.assets.length ? "Screenshot" : "Saved item");
  const failed = cap.status === "failed";
  return (
    <li className="reading">
      {cap.assets[0] ? <img className="thumb" src={assetUrl(cap.assets[0])} alt="" /> : null}
      <span className="reading-text">
        {failed ? "Couldn't read: " : "Reading… "}
        {label}
      </span>
      {failed ? (
        <button type="button" className="btn btn-sm btn-quiet" onClick={() => retry.mutate()} disabled={retry.isPending}>
          <RotateCw size={16} aria-hidden="true" /> Retry
        </button>
      ) : (
        <Spinner label="Reading" />
      )}
    </li>
  );
}

function Group({ title, items, today, hot, currentId }: {
  title: string;
  items: ItemSummary[];
  today: string;
  hot?: boolean;
  currentId?: string;
}) {
  if (!items.length) return null;
  return (
    <section className="section" aria-label={title}>
      <div className="section-head">
        <h2 className={`section-title ${hot ? "hot" : ""}`}>{title}</h2>
        <span className="count">{items.length}</span>
      </div>
      <ul className="card-list">
        {items.map((it) => (
          <ItemCard key={it.id} item={it} today={today} current={it.id === currentId} />
        ))}
      </ul>
    </section>
  );
}

function EmptyCrate({ onCapture }: { onCapture: () => void }) {
  return (
    <div className="empty">
      <div className="vinyl" aria-hidden="true" />
      <h2>Your crate is empty</h2>
      <p>Save an Instagram post, a screenshot or a link. We'll work out when you can actually go.</p>
      <button type="button" className="btn btn-primary" onClick={onCapture}>
        Save something
      </button>
      <Link className="text-link" to="/settings#shortcut">
        Set up the iPhone Shortcut
      </Link>
    </div>
  );
}

function RibbonView() {
  const { data, isLoading, error } = useRibbon(35);
  if (isLoading) return <PageLoading />;
  if (error) return <p className="error">{error.message}</p>;
  if (!data?.rows.length)
    return (
      <div className="empty">
        <h2>Nothing on the calendar</h2>
        <p>Exhibitions, pop-ups and gigs with known dates show up here side by side.</p>
      </div>
    );
  return (
    <section className="section" aria-label="Calendar of the next five weeks">
      <Ribbon data={data} />
      <RibbonLegend />
    </section>
  );
}

function bySomedayArea(items: ItemSummary[]): [string, ItemSummary[]][] {
  const groups = new Map<string, ItemSummary[]>();
  for (const it of items) {
    const area = it.place?.area || "Somewhere in Seoul";
    groups.set(area, [...(groups.get(area) ?? []), it]);
  }
  return [...groups.entries()].sort((a, b) => b[1].length - a[1].length);
}

export function CrateScreen({ onCapture, currentId }: { onCapture: () => void; currentId?: string }) {
  const [params, setParams] = useSearchParams();
  const view = (params.get("view") as View) || "last";
  const { data, isLoading, error } = useCrate();

  const setView = (v: View) => {
    const next = new URLSearchParams(params);
    if (v === "last") next.delete("view");
    else next.set("view", v);
    setParams(next, { replace: true });
  };

  const total = data ? data.inbox.length + data.timed.length + data.someday.length + data.processing.length : 0;

  return (
    <div>
      <header className="page-head">
        <div>
          <h1 className="page-title">Crate</h1>
          {data ? <p className="page-sub">{day(data.today)}</p> : null}
        </div>
      </header>
      <div className="sticky-controls">
        <div className="segmented" role="group" aria-label="View">
          {(
            [
              ["last", "Last call"],
              ["ribbon", "Calendar"],
              ["someday", "Someday"],
            ] as [View, string][]
          ).map(([v, label]) => (
            <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}>
              {label}
            </button>
          ))}
        </div>
      </div>

      {isLoading ? <PageLoading /> : null}
      {error ? (
        <p className="error" role="alert">
          <AlertCircle size={16} aria-hidden="true" /> {error.message}
        </p>
      ) : null}

      {data && total === 0 ? <EmptyCrate onCapture={onCapture} /> : null}

      {data && total > 0 ? (
        <>
          {data.processing.length ? (
            <section className="section" aria-label="Being read">
              <ul className="card-list">
                {data.processing.map((c) => (
                  <Reading key={c.id} cap={c} />
                ))}
              </ul>
            </section>
          ) : null}
          {view !== "ribbon" ? (
            <Group title="Needs a look" items={data.inbox} today={data.today} currentId={currentId} />
          ) : null}

          {view === "last" ? (
            <>
              {GROUPS.map((g) => (
                <Group
                  key={g.title}
                  title={g.title}
                  hot={g.hot}
                  today={data.today}
                  currentId={currentId}
                  items={data.timed.filter((i) => g.tiers.includes(i.outlook.tier))}
                />
              ))}
              {!data.timed.length && !data.inbox.length ? (
                <div className="empty">
                  <h2>Nothing time-boxed</h2>
                  <p>Exhibitions, pop-ups and gigs you save will line up here by how soon they end.</p>
                </div>
              ) : null}
            </>
          ) : null}

          {view === "ribbon" ? <RibbonView /> : null}

          {view === "someday" ? (
            data.someday.length ? (
              bySomedayArea(data.someday).map(([area, items]) => (
                <Group key={area} title={area} items={items} today={data.today} currentId={currentId} />
              ))
            ) : (
              <div className="empty">
                <h2>No places yet</h2>
                <p>LP bars, cafés and spots with no end date wait here until you're nearby.</p>
              </div>
            )
          ) : null}
        </>
      ) : null}
    </div>
  );
}
