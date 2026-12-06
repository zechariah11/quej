import { useEffect, useState, useSyncExternalStore } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import { CaptureSheet } from "./components/CaptureSheet";
import { Layout } from "./components/Layout";
import { PageLoading } from "./components/Spinner";
import { useCrate, useSession } from "./hooks";
import { Login, Setup } from "./screens/Auth";
import { CrateScreen } from "./screens/Crate";
import { HistoryScreen } from "./screens/History";
import { ItemScreen } from "./screens/Item";
import { SettingsScreen } from "./screens/Settings";

function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (cb) => {
      const m = window.matchMedia(query);
      m.addEventListener("change", cb);
      return () => m.removeEventListener("change", cb);
    },
    () => window.matchMedia(query).matches,
  );
}

function localToday(): string {
  // Seoul date, matching the server.
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" }).format(new Date());
}

function useToday(): string {
  const { data } = useCrate();
  return data?.today ?? localToday();
}

function ItemRoute({ onCapture }: { onCapture: () => void }) {
  const { id } = useParams();
  const wide = useMedia("(min-width: 1100px)");
  const today = useToday();
  const { pathname } = useLocation();
  useEffect(() => window.scrollTo(0, 0), [pathname]);
  if (!id) return <Navigate to="/" replace />;
  if (wide)
    return (
      <main className="main wide split">
        <div className="pane-list">
          <CrateScreen onCapture={onCapture} currentId={id} />
        </div>
        <div className="pane-detail">
          <ItemScreen id={id} today={today} inSplit />
        </div>
      </main>
    );
  return (
    <main className="main">
      <ItemScreen id={id} today={today} />
    </main>
  );
}

function CaptureRoute({ open }: { open: (text: string) => void }) {
  // /capture?text=…&url=… opens the sheet prefilled (handy from other apps and home-screen links).
  const [params] = useSearchParams();
  const navigate = useNavigate();
  useEffect(() => {
    const text = [params.get("text"), params.get("url")].filter(Boolean).join("\n");
    open(text);
    navigate("/", { replace: true });
  }, [params, open, navigate]);
  return null;
}

function Signed() {
  const [capture, setCapture] = useState<{ open: boolean; text: string }>({ open: false, text: "" });
  const openCapture = (text = "") => setCapture({ open: true, text });
  const today = useToday();
  return (
    <Layout onCapture={() => openCapture()}>
      <Routes>
        <Route
          path="/"
          element={
            <main className="main">
              <CrateScreen onCapture={() => openCapture()} />
            </main>
          }
        />
        <Route path="/item/:id" element={<ItemRoute onCapture={() => openCapture()} />} />
        <Route
          path="/settings"
          element={
            <main className="main">
              <SettingsScreen />
            </main>
          }
        />
        <Route
          path="/history"
          element={
            <main className="main">
              <HistoryScreen today={today} />
            </main>
          }
        />
        <Route path="/capture" element={<CaptureRoute open={openCapture} />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <CaptureSheet
        open={capture.open}
        initialText={capture.text}
        onClose={() => setCapture({ open: false, text: "" })}
      />
    </Layout>
  );
}

export function App() {
  const { data: session, isLoading, error } = useSession();
  if (isLoading) return <PageLoading />;
  if (error || !session)
    return (
      <main className="auth">
        <div className="auth-card center">
          <h1 className="page-title">Can't reach quej</h1>
          <p className="auth-lede">{error?.message ?? "The server didn't answer."}</p>
          <button type="button" className="btn btn-primary" onClick={() => window.location.reload()}>
            Try again
          </button>
        </div>
      </main>
    );
  if (session.setup_required) return <Setup />;
  if (!session.authenticated) return <Login />;
  return <Signed />;
}
