// Temporary read contracts for routes not yet exported by backend OpenAPI.
// Replace these with generated paths once the backend implements section 8.
export const departments = [
  "SALES",
  "OPS",
  "DOCS",
  "FIN",
  "CUS",
  "EXC",
  "INFO",
] as const;
export type Department = (typeof departments)[number];
export type Priority = "high" | "normal" | "low";
export interface Task {
  id: number;
  job_id: number;
  email_id: number | null;
  department: Department;
  title: string;
  priority: Priority;
  status: "open" | "in_progress" | "done";
  due_at: string;
  escalated: boolean;
  reference_no: string;
  customer_name: string;
}
export interface ReviewEmail {
  id: number;
  from_addr: string;
  subject: string;
  body_text: string;
  received_at: string;
  status: "needs_review";
  confidence: number;
}
export interface Overview {
  emails_processed: number;
  pending: number;
  overdue: number;
  needs_review: number;
  average_response_minutes: number;
  by_department: Record<string, number>;
}
type Get<T, Q = never> = {
  get: {
    parameters: { query?: Q };
    responses: { 200: { content: { "application/json": T } } };
  };
};
export interface PendingPaths {
  "/tasks": Get<
    Task[],
    { department?: string; status?: string; overdue?: boolean }
  >;
  "/emails": Get<ReviewEmail[], { status?: string; limit?: number }>;
  "/stats/overview": Get<Overview>;
}
