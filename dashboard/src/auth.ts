import { useSyncExternalStore } from "react";
import type { components } from "./api/schema";
export type User = Omit<components["schemas"]["UserResponse"], "role"> & {
  role: "staff" | "manager" | "admin";
};
export interface Session {
  token: string;
  user: User;
}
const key = "gss.session";
const listeners = new Set<() => void>();
function restore(): Session | null {
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(key) || "null");
    if (
      !value ||
      typeof value !== "object" ||
      !("token" in value) ||
      typeof value.token !== "string" ||
      !("user" in value)
    )
      return null;
    const user = value.user;
    if (
      !user ||
      typeof user !== "object" ||
      !("id" in user) ||
      typeof user.id !== "number" ||
      !("name" in user) ||
      typeof user.name !== "string" ||
      !("email" in user) ||
      typeof user.email !== "string" ||
      !("department" in user) ||
      !(user.department === null || typeof user.department === "string") ||
      !("role" in user) ||
      !["staff", "manager", "admin"].includes(String(user.role))
    )
      return null;
    const payload: unknown = JSON.parse(
      atob(value.token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")),
    );
    if (
      !payload ||
      typeof payload !== "object" ||
      !("exp" in payload) ||
      typeof payload.exp !== "number" ||
      payload.exp * 1000 <= Date.now()
    )
      return null;
    return value as Session;
  } catch {
    return null;
  }
}
let current = restore();
export function setSession(session: Session | null) {
  current = session;
  try {
    if (session) sessionStorage.setItem(key, JSON.stringify(session));
    else sessionStorage.removeItem(key);
  } catch {
    /* In-memory sessions still work when storage is disabled. */
  }
  listeners.forEach((fn) => fn());
}
export function getSession() {
  return current;
}
export function useSession() {
  return useSyncExternalStore(
    (fn) => {
      listeners.add(fn);
      return () => {
        listeners.delete(fn);
      };
    },
    () => current,
  );
}
