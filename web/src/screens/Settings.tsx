import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, KeyRound, LogOut, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useLocation } from "react-router";
import { api } from "../api";
import { useToast } from "../components/Toast";
import { WEEKDAYS, fromTimeInput, hhmm, toTimeInput } from "../format";
import { keys, useAvailability, useSession, useTokens } from "../hooks";
import type { Block, Session } from "../types";
import { PasswordInput } from "./Auth";

// ---- free time --------------------------------------------------------------------------------

interface DayDraft {
  on: boolean;
  start: string;
  end: string;
}

function toDrafts(blocks: Block[]): DayDraft[] {
  return WEEKDAYS.map((_, wd) => {
    const b = blocks.find((x) => x.weekday === wd);
    return b ? { on: true, start: toTimeInput(b.start), end: toTimeInput(b.end) } : { on: false, start: "19:00", end: "00:00" };
  });
}

function FreeTime() {
  const { data } = useAvailability();
  const qc = useQueryClient();
  const toast = useToast();
  const [days, setDays] = useState<DayDraft[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (data) setDays(toDrafts(data.blocks));
  }, [data]);

  const save = useMutation({
    mutationFn: (blocks: Block[]) => api.put<{ blocks: Block[]; is_default: boolean }>("/api/settings/availability", { blocks }),
    onSuccess: (res) => {
      qc.setQueryData(keys.availability, res);
      void qc.invalidateQueries({ queryKey: keys.crate });
      void qc.invalidateQueries({ queryKey: ["ribbon"] });
      void qc.invalidateQueries({ queryKey: ["item"] });
      toast("Free time saved — chances recounted");
    },
    onError: (e: Error) => setError(e.message),
  });

  if (!days) return null;

  function submit() {
    setError(null);
    const blocks: Block[] = [];
    days!.forEach((d, wd) => {
      if (!d.on) return;
      const s = fromTimeInput(d.start);
      let e = fromTimeInput(d.end);
      if (s == null || e == null) return;
      if (e <= s) e += 1440; // "19:00 – 02:00" runs past midnight
      blocks.push({ weekday: wd, start: s, end: Math.min(e, 1800) });
    });
    if (!blocks.length) return setError("Turn on at least one day.");
    save.mutate(blocks);
  }

  return (
    <section className="panel" id="free-time" aria-labelledby="free-title">
      <h3 id="free-title">Your free time</h3>
      <p className="hint">
        When you can usually go out. Chances left are counted from these hours.
        {data?.is_default ? " These are the defaults — make them yours." : ""}
      </p>
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      <div style={{ marginTop: 8 }}>
        {days.map((d, wd) => (
          <div className="avail-row" key={WEEKDAYS[wd]}>
            <strong>{WEEKDAYS[wd]}</strong>
            <input
              type="checkbox"
              className="switch-input"
              checked={d.on}
              aria-label={`Free on ${WEEKDAYS[wd]}`}
              onChange={(e) => setDays(days.map((x, j) => (j === wd ? { ...x, on: e.target.checked } : x)))}
            />
            {d.on ? (
              <div className="time-pair">
                <input
                  className="input"
                  type="time"
                  aria-label={`${WEEKDAYS[wd]} from`}
                  value={d.start}
                  onChange={(e) => setDays(days.map((x, j) => (j === wd ? { ...x, start: e.target.value } : x)))}
                />
                <span aria-hidden="true">–</span>
                <input
                  className="input"
                  type="time"
                  aria-label={`${WEEKDAYS[wd]} until`}
                  value={d.end}
                  onChange={(e) => setDays(days.map((x, j) => (j === wd ? { ...x, end: e.target.value } : x)))}
                />
              </div>
            ) : (
              <span className="muted">Busy</span>
            )}
          </div>
        ))}
      </div>
      <button type="button" className="btn btn-primary btn-block" style={{ marginTop: 12 }} onClick={submit} disabled={save.isPending}>
        {save.isPending ? "Saving…" : "Save free time"}
      </button>
    </section>
  );
}

// ---- iPhone Shortcut --------------------------------------------------------------------------

function CopyButton({ text, label }: { text: string; label: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="btn btn-sm"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setDone(true);
          setTimeout(() => setDone(false), 1800);
        } catch {
          /* the text is selectable as a fallback */
        }
      }}
    >
      {done ? <Check size={16} aria-hidden="true" /> : <Copy size={16} aria-hidden="true" />} {done ? "Copied" : label}
    </button>
  );
}

function Shortcut() {
  const { data: tokens } = useTokens();
  const qc = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState("iPhone Shortcut");
  const [fresh, setFresh] = useState<string | null>(null);
  const endpoint = `${window.location.origin}/api/captures`;

  const create = useMutation({
    mutationFn: () => api.post<{ token: string }>("/api/tokens", { name }),
    onSuccess: (res) => {
      setFresh(res.token);
      void qc.invalidateQueries({ queryKey: keys.tokens });
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api.del(`/api/tokens/${id}`),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: keys.tokens });
      toast("Key revoked");
    },
  });

  return (
    <section className="panel" id="shortcut" aria-labelledby="shortcut-title">
      <h3 id="shortcut-title">Save from the share sheet</h3>
      <p className="hint">
        An iPhone Shortcut sends screenshots and links straight into your crate from any app's Share button. It
        uses a key that can only add things — it can't read your crate.
      </p>

      {fresh ? (
        <div className="token-reveal" style={{ marginTop: 12 }}>
          <strong>Your new key — copy it now. It won't be shown again.</strong>
          <code>{fresh}</code>
          <div className="input-row">
            <CopyButton text={fresh} label="Copy key" />
            <button type="button" className="btn btn-sm btn-quiet" onClick={() => setFresh(null)}>
              Done
            </button>
          </div>
        </div>
      ) : (
        <form
          className="input-row"
          style={{ marginTop: 12 }}
          onSubmit={(e) => {
            e.preventDefault();
            create.mutate();
          }}
        >
          <input className="input" value={name} onChange={(e) => setName(e.target.value)} aria-label="Key name" maxLength={80} required />
          <button type="submit" className="btn btn-primary" disabled={create.isPending}>
            <KeyRound size={16} aria-hidden="true" /> Create key
          </button>
        </form>
      )}
      {create.error ? <p className="error">{create.error.message}</p> : null}

      <details style={{ marginTop: 14 }}>
        <summary className="label" style={{ minHeight: 44, display: "flex", alignItems: "center", cursor: "pointer" }}>
          How to set up the Shortcut (2 minutes)
        </summary>
        <p className="hint">Make two small shortcuts. The share sheet shows the right one for what you're sharing.</p>
        <ol className="steps">
          <li>
            Open <strong>Shortcuts</strong>, tap <strong>+</strong>, and name it <code>Save screenshot to quej</code>.
          </li>
          <li>
            Tap the <strong>ⓘ</strong> button, turn on <strong>Show in Share Sheet</strong>, and set it to receive{" "}
            <strong>Images</strong> only.
          </li>
          <li>
            Add <strong>Get Contents of URL</strong>. URL: <code>{endpoint}</code>{" "}
            <CopyButton text={endpoint} label="Copy" />
          </li>
          <li>
            Tap <strong>Show More</strong>. Method: <code>POST</code>. Add a header: key <code>Authorization</code>,
            value <code>Bearer </code> followed by your key (one space after Bearer).
          </li>
          <li>
            Request Body: <strong>Form</strong>. Add a <strong>File</strong> field with key <code>file</code> and value{" "}
            <strong>Shortcut Input</strong>.
          </li>
          <li>
            Add <strong>Get Dictionary Value</strong> for key <code>message</code> from Contents of URL, then{" "}
            <strong>Show Notification</strong> with the Dictionary Value. You'll see “Saved … to your crate ✓”.
          </li>
          <li>
            Duplicate the shortcut, rename it <code>Save link to quej</code>, set it to receive <strong>URLs</strong>,{" "}
            <strong>Text</strong> and <strong>Safari web pages</strong>, and change the form field to a{" "}
            <strong>Text</strong> field with key <code>text</code>.
          </li>
        </ol>
        <p className="hint">
          Tip: on Instagram, take a screenshot of the post (dates and venue in view), tap the thumbnail, then Share →
          Save screenshot to quej. If you share several screenshots at once and only one arrives, send them one by
          one or use the + button here.
        </p>
      </details>

      {tokens?.length ? (
        <div style={{ marginTop: 12 }}>
          <span className="label">Active keys</span>
          {tokens.map((t) => (
            <div className="token-item" key={t.id}>
              <span>
                {t.name}
                <small className="mono">
                  {t.prefix}… · {t.last_used_at ? `last used ${new Date(t.last_used_at).toLocaleDateString()}` : "never used"}
                </small>
              </span>
              <button
                type="button"
                className="btn btn-sm btn-quiet btn-danger"
                onClick={() => {
                  if (window.confirm(`Revoke “${t.name}”? Shortcuts using it will stop working.`)) revoke.mutate(t.id);
                }}
              >
                <Trash2 size={16} aria-hidden="true" /> Revoke
              </button>
            </div>
          ))}
        </div>
      ) : null}
    </section>
  );
}

// ---- account ------------------------------------------------------------------------------------

function Account({ session }: { session: Session }) {
  const toast = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const change = useMutation({
    mutationFn: () => api.post<Session>("/api/auth/password", { current_password: current, new_password: next }),
    onSuccess: () => {
      setCurrent("");
      setNext("");
      toast("Password changed. Other devices were signed out.");
    },
  });
  const signOut = useMutation({
    mutationFn: (everywhere: boolean) => api.post(everywhere ? "/api/auth/logout-all" : "/api/auth/logout"),
    onSuccess: () => {
      // A full reload leaves nothing from this account in memory.
      window.location.assign("/");
    },
  });
  return (
    <section className="panel" aria-labelledby="account-title">
      <h3 id="account-title">Account</h3>
      <p className="hint" style={{ marginBottom: 12 }}>
        Signed in as <strong>{session.username}</strong>.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          change.mutate();
        }}
      >
        {change.error ? (
          <p className="error" role="alert">
            {change.error.message}
          </p>
        ) : null}
        <div className="field">
          <label className="label" htmlFor="pw-current">
            Current password
          </label>
          <PasswordInput id="pw-current" value={current} onChange={setCurrent} autoComplete="current-password" />
        </div>
        <div className="field">
          <label className="label" htmlFor="pw-new">
            New password
          </label>
          <PasswordInput id="pw-new" value={next} onChange={setNext} autoComplete="new-password" />
        </div>
        <button type="submit" className="btn btn-block" disabled={change.isPending || !current || next.length < 12}>
          Change password
        </button>
      </form>
      <div className="actions">
        <button type="button" className="btn" onClick={() => signOut.mutate(false)}>
          <LogOut size={18} aria-hidden="true" /> Sign out
        </button>
        <button type="button" className="btn btn-danger" onClick={() => signOut.mutate(true)}>
          Sign out everywhere
        </button>
      </div>
    </section>
  );
}

function Features({ session }: { session: Session }) {
  const row = (on: boolean, title: string, off: string) => (
    <div className="token-item">
      <span>
        {title}
        <small>{on ? "On" : off}</small>
      </span>
      <span className={`chip ${on ? "" : "warn"}`}>{on ? "On" : "Off"}</span>
    </div>
  );
  return (
    <section className="panel" aria-labelledby="features-title">
      <h3 id="features-title">Reading & maps</h3>
      {row(session.features.ai, "Read screenshots automatically", "Needs an Anthropic API key on the server. Text captions are still read.")}
      {row(session.features.maps, "Match venues to map places", "Needs a Kakao REST API key on the server.")}
      <p className="hint" style={{ marginTop: 8 }}>
        Times are Seoul time. Typical hours (marked ~) are used until real ones are known — around{" "}
        <span className="mono">{hhmm(19 * 60)}</span> for galleries.
      </p>
    </section>
  );
}

export function SettingsScreen() {
  const { data: session } = useSession();
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView({ block: "start" });
  }, [hash]);
  if (!session) return null;
  return (
    <div>
      <header className="page-head">
        <h1 className="page-title">Settings</h1>
      </header>
      <FreeTime />
      <Shortcut />
      <Features session={session} />
      <Account session={session} />
      <p className="hint center" style={{ marginTop: 24 }}>
        quej · your saves stay on your server
      </p>
    </div>
  );
}
