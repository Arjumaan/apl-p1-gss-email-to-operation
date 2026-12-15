import { useQuery, useMutation } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";
import { api, unwrap, queryClient, branchApi } from "./client";
import type { Category } from "./contracts";
export const POLL_INTERVAL = 3000;
let clock = Date.now();
const clockListeners = new Set<() => void>();
let clockTimer: number | undefined;
function subscribeClock(listener: () => void) {
  clockListeners.add(listener);
  if (clockTimer === undefined)
    clockTimer = window.setInterval(() => {
      clock = Date.now();
      clockListeners.forEach((fn) => fn());
    }, POLL_INTERVAL);
  return () => {
    clockListeners.delete(listener);
    if (!clockListeners.size) {
      window.clearInterval(clockTimer);
      clockTimer = undefined;
    }
  };
}
export const useClock = () => useSyncExternalStore(subscribeClock, () => clock);
function subscribeOnline(listener: () => void) {
  window.addEventListener("online", listener);
  window.addEventListener("offline", listener);
  return () => {
    window.removeEventListener("online", listener);
    window.removeEventListener("offline", listener);
  };
}
export const useOnline = () =>
  useSyncExternalStore(subscribeOnline, () => navigator.onLine);
export const refresh = () => queryClient.invalidateQueries();
export const useTasks = (department: string) =>
  useQuery({
    queryKey: ["tasks", department],
    queryFn: async () =>
      unwrap(
        await api.GET("/tasks", {
          params: { query: { department: department || undefined } },
        }),
      ),
    refetchInterval: POLL_INTERVAL,
  });
export const useDrafts = () =>
  useQuery({
    queryKey: ["drafts"],
    queryFn: async () =>
      unwrap(await api.GET("/drafts", { params: { query: { status: "" } } })),
    refetchInterval: POLL_INTERVAL,
  });
export const useReview = () =>
  useQuery({
    queryKey: ["emails", "needs_review"],
    queryFn: async () =>
      unwrap(
        await api.GET("/emails", {
          params: { query: { status: "needs_review", limit: 100 } },
        }),
      ),
    refetchInterval: POLL_INTERVAL,
  });
export const useBoardEmails = () =>
  useQuery({
    queryKey: ["emails", "board"],
    queryFn: async () =>
      unwrap(await api.GET("/emails", { params: { query: { limit: 1000 } } })),
    refetchInterval: POLL_INTERVAL,
  });
export const useEmail = (id: number | null) =>
  useQuery({
    queryKey: ["email", id],
    enabled: id !== null,
    queryFn: async () =>
      unwrap(
        await api.GET("/emails/{email_id}", {
          params: { path: { email_id: id! } },
        }),
      ),
    refetchInterval: POLL_INTERVAL,
  });
export const useOverview = () =>
  useQuery({
    queryKey: ["overview"],
    queryFn: async () => unwrap(await api.GET("/stats/overview")),
    refetchInterval: POLL_INTERVAL,
  });
export const useHealth = () =>
  useQuery({
    queryKey: ["health"],
    queryFn: async () => unwrap(await api.GET("/health")),
    refetchInterval: POLL_INTERVAL,
  });
export const useSettings = () =>
  useQuery({
    queryKey: ["settings"],
    queryFn: async () => unwrap(await api.GET("/settings")),
  });
export const useTaskUpdate = (id: number) =>
  useMutation({
    mutationFn: async (status: "in_progress" | "done") =>
      unwrap(
        await api.PATCH("/tasks/{task_id}", {
          params: { path: { task_id: id } },
          body: { status },
        }),
      ),
    onSuccess: refresh,
  });
export const useCorrection = (id: number) =>
  useMutation({
    mutationFn: async (category: Category) =>
      unwrap(
        await api.PATCH("/emails/{email_id}/category", {
          params: { path: { email_id: id } },
          body: { category },
        }),
      ),
    onSettled: refresh,
  });
export const useBranch = (token: string) =>
  useQuery({
    queryKey: ["branch", token],
    enabled: !!token,
    queryFn: async () =>
      unwrap(
        await branchApi.GET("/branch-screen", { params: { query: { token } } }),
      ),
    refetchInterval: POLL_INTERVAL,
    refetchIntervalInBackground: true,
  });
