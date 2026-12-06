import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Eye, EyeOff } from "lucide-react";
import { useState } from "react";
import { api } from "../api";
import { Brand } from "../components/Layout";
import { keys } from "../hooks";
import type { Session } from "../types";

function PasswordInput(props: {
  value: string;
  onChange: (v: string) => void;
  autoComplete: string;
  id: string;
}) {
  const [show, setShow] = useState(false);
  return (
    <div className="password-wrap">
      <input
        id={props.id}
        className="input"
        type={show ? "text" : "password"}
        value={props.value}
        onChange={(e) => props.onChange(e.target.value)}
        autoComplete={props.autoComplete}
        autoCapitalize="none"
        autoCorrect="off"
        spellCheck={false}
        required
      />
      <button
        type="button"
        className="icon-btn"
        onClick={() => setShow((s) => !s)}
        aria-label={show ? "Hide password" : "Show password"}
        aria-pressed={show}
      >
        {show ? <EyeOff size={20} /> : <Eye size={20} />}
      </button>
    </div>
  );
}

export { PasswordInput };

export function Login() {
  const qc = useQueryClient();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const login = useMutation({
    mutationFn: () => api.post<Session>("/api/auth/login", { username, password }),
    onSuccess: (s) => {
      // Drop anything cached for a previous account, then show the app.
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "session" });
      qc.setQueryData(keys.session, s);
    },
  });
  return (
    <main className="auth">
      <form
        className="auth-card"
        onSubmit={(e) => {
          e.preventDefault();
          login.mutate();
        }}
      >
        <Brand />
        <p className="auth-lede">Everything you saved to see in Seoul, before it's gone.</p>
        {login.error ? (
          <p className="error" role="alert">
            {login.error.message}
          </p>
        ) : null}
        <label className="field">
          <span>Username</span>
          <input
            className="input"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            required
          />
        </label>
        <div className="field">
          <label className="label" htmlFor="login-password">
            Password
          </label>
          <PasswordInput id="login-password" value={password} onChange={setPassword} autoComplete="current-password" />
        </div>
        <button type="submit" className="btn btn-primary btn-block" disabled={login.isPending}>
          {login.isPending ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}

export function Setup() {
  const qc = useQueryClient();
  const [code, setCode] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const setup = useMutation({
    mutationFn: () => api.post<Session>("/api/setup", { code, username, password }),
    onSuccess: (s) => qc.setQueryData(keys.session, s),
  });
  const short = password.length > 0 && password.length < 12;
  return (
    <main className="auth">
      <form
        className="auth-card"
        onSubmit={(e) => {
          e.preventDefault();
          setup.mutate();
        }}
      >
        <Brand />
        <p className="auth-lede">
          Welcome. Create your account. The setup code is printed in the server's log the first time it starts.
        </p>
        {setup.error ? (
          <p className="error" role="alert">
            {setup.error.message}
          </p>
        ) : null}
        <label className="field">
          <span>Setup code</span>
          <input
            className="input mono"
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            placeholder="XXXXX-XXXXX"
            autoComplete="one-time-code"
            autoCapitalize="characters"
            autoCorrect="off"
            spellCheck={false}
            required
          />
        </label>
        <label className="field">
          <span>Username</span>
          <input
            className="input"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            pattern="[A-Za-z0-9][A-Za-z0-9._\-]{1,31}"
            title="2–32 letters, numbers, dots, dashes or underscores"
            autoComplete="username"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            required
          />
        </label>
        <div className="field">
          <label className="label" htmlFor="setup-password">
            Password
          </label>
          <PasswordInput id="setup-password" value={password} onChange={setPassword} autoComplete="new-password" />
          <p className="hint" aria-live="polite">
            {short ? `${12 - password.length} more characters.` : "At least 12 characters. A short phrase works well."}
          </p>
        </div>
        <button type="submit" className="btn btn-primary btn-block" disabled={setup.isPending}>
          {setup.isPending ? "Creating…" : "Create account"}
        </button>
      </form>
    </main>
  );
}
