// Same-origin JSON client. Cookies carry the session; writes echo the CSRF cookie in a header.

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function csrfToken(): string | null {
  for (const part of document.cookie.split(";")) {
    const [rawKey, ...rest] = part.trim().split("=");
    if (rawKey === "__Host-quej_csrf" || rawKey === "quej_csrf") return decodeURIComponent(rest.join("="));
  }
  return null;
}

const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  let payload: BodyInit | undefined;
  if (body instanceof FormData) {
    payload = body;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  if (UNSAFE.has(method)) {
    let token = csrfToken();
    if (!token) {
      // First write in a fresh browser: any API read hands out the CSRF cookie.
      await fetch("/api/session", { credentials: "same-origin" });
      token = csrfToken();
    }
    if (token) headers["X-CSRF-Token"] = token;
  }
  let res: Response;
  try {
    res = await fetch(path, { method, headers, body: payload, credentials: "same-origin", cache: "no-store" });
  } catch {
    throw new ApiError(0, "You seem to be offline. Try again when you're connected.");
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data && typeof data.detail === "string" ? data.detail : null;
    const fallback = res.status === 401 ? "Sign in to continue." : `Something went wrong (${res.status}).`;
    let message = detail ?? fallback;
    if (!detail && Array.isArray(data?.detail) && data.detail[0]?.msg) message = String(data.detail[0].msg);
    throw new ApiError(res.status, message);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  put: <T>(path: string, body: unknown) => request<T>("PUT", path, body),
  patch: <T>(path: string, body: unknown) => request<T>("PATCH", path, body),
  del: <T>(path: string) => request<T>("DELETE", path),
};

export function assetUrl(id: string, size: "thumb" | "full" = "thumb"): string {
  return `/api/assets/${encodeURIComponent(id)}?size=${size}`;
}
