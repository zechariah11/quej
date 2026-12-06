import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type { Block, Crate, ItemDetail, ItemSummary, Ribbon, Session, TokenJson } from "./types";

export const keys = {
  session: ["session"] as const,
  crate: ["crate"] as const,
  ribbon: (days: number) => ["ribbon", days] as const,
  item: (id: string) => ["item", id] as const,
  history: ["history"] as const,
  availability: ["availability"] as const,
  tokens: ["tokens"] as const,
};

export function useSession() {
  return useQuery({ queryKey: keys.session, queryFn: () => api.get<Session>("/api/session"), staleTime: 60_000 });
}

export function useCrate() {
  return useQuery({
    queryKey: keys.crate,
    queryFn: () => api.get<Crate>("/api/crate"),
    // While saves are being read, check back every couple of seconds.
    refetchInterval: (q) => {
      const p = q.state.data?.processing ?? [];
      return p.some((c) => c.status === "queued" || c.status === "processing") ? 2000 : false;
    },
  });
}

export function useRibbon(days: number) {
  return useQuery({ queryKey: keys.ribbon(days), queryFn: () => api.get<Ribbon>(`/api/ribbon?days=${days}`) });
}

export function useItem(id: string | undefined) {
  return useQuery({
    queryKey: keys.item(id ?? ""),
    queryFn: () => api.get<ItemDetail>(`/api/intentions/${id}`),
    enabled: Boolean(id),
  });
}

export function useHistory() {
  return useQuery({ queryKey: keys.history, queryFn: () => api.get<ItemSummary[]>("/api/history") });
}

export function useAvailability() {
  return useQuery({
    queryKey: keys.availability,
    queryFn: () => api.get<{ blocks: Block[]; is_default: boolean }>("/api/settings/availability"),
  });
}

export function useTokens() {
  return useQuery({ queryKey: keys.tokens, queryFn: () => api.get<TokenJson[]>("/api/tokens") });
}

/** After any change to an item, refresh everything that shows it. */
export function useRefreshItems() {
  const qc = useQueryClient();
  return (id?: string) => {
    void qc.invalidateQueries({ queryKey: keys.crate });
    void qc.invalidateQueries({ queryKey: ["ribbon"] });
    void qc.invalidateQueries({ queryKey: keys.history });
    if (id) void qc.invalidateQueries({ queryKey: keys.item(id) });
  };
}

export function usePatchItem(id: string) {
  const qc = useQueryClient();
  const refresh = useRefreshItems();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api.patch<ItemDetail>(`/api/intentions/${id}`, body),
    onSuccess: (data) => {
      qc.setQueryData(keys.item(id), data);
      refresh();
    },
  });
}

export function useSaveDetails(id: string) {
  const qc = useQueryClient();
  const refresh = useRefreshItems();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api.put<ItemDetail>(`/api/intentions/${id}/details`, body),
    onSuccess: (data) => {
      qc.setQueryData(keys.item(id), data);
      refresh();
    },
  });
}
