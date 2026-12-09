import { useQuery } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";
import { api, unwrap } from "./client";
export const POLL_INTERVAL = 3000;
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
    queryKey: ["drafts", "pending"],
    queryFn: async () =>
      unwrap(
        await api.GET("/drafts", { params: { query: { status: "pending" } } }),
      ),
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
