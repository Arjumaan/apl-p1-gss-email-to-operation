import createClient from "openapi-fetch";
import { QueryClient } from "@tanstack/react-query";
import type { paths } from "./schema";
import { getSession, setSession } from "../auth";
export const baseUrl = (import.meta.env.VITE_API_URL || "/api").replace(
  /\/$/,
  "",
);
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: false, staleTime: 2000, refetchOnWindowFocus: true },
  },
});
export const api = createClient<paths>({ baseUrl });
export const branchApi = createClient<paths>({ baseUrl });
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}
api.use({
  onRequest({ request }) {
    const token = getSession()?.token;
    if (token) request.headers.set("Authorization", "Bearer " + token);
    return request;
  },
  onResponse({ request, response }) {
    if (response.status === 401 && !request.url.endsWith("/auth/login")) {
      setSession(null);
      queryClient.clear();
    }
    return response;
  },
});
export function unwrap<T>(result: {
  data?: T;
  error?: unknown;
  response: Response;
}): T {
  if (!result.response.ok || result.data === undefined) {
    const error = result.error;
    const detail =
      error &&
      typeof error === "object" &&
      "detail" in error &&
      typeof error.detail === "string"
        ? error.detail
        : "Request failed (" + result.response.status + "). Please try again.";
    throw new ApiError(detail, result.response.status);
  }
  return result.data;
}
