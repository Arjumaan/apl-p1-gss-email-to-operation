import { http, HttpResponse } from "msw";
import { setupWorker } from "msw/browser";
import { baseUrl } from "../api/client";
import type { Task, ReviewEmail } from "../api/contracts";
import { preview } from "./status";
const relative = (minutes: number) =>
  new Date(Date.now() + minutes * 60000).toISOString();
const tasks: Task[] = [
  {
    id: 101,
    job_id: 101,
    email_id: 101,
    department: "SALES",
    title: "Prepare quotation · Mumbai to Jebel Ali",
    priority: "high",
    status: "open",
    due_at: relative(25),
    escalated: false,
    reference_no: "GSS-SALES-2026-00101",
    customer_name: "Aster Exports",
  },
  {
    id: 102,
    job_id: 102,
    email_id: 102,
    department: "SALES",
    title: "Confirm space for 2 × 40HC",
    priority: "normal",
    status: "in_progress",
    due_at: relative(85),
    escalated: false,
    reference_no: "GSS-SALES-2026-00102",
    customer_name: "Harbor Textiles",
  },
  {
    id: 103,
    job_id: 103,
    email_id: 103,
    department: "SALES",
    title: "Send requested sailing options",
    priority: "low",
    status: "done",
    due_at: relative(150),
    escalated: false,
    reference_no: "GSS-SALES-2026-00103",
    customer_name: "Cedar Trading",
  },
  {
    id: 104,
    job_id: 104,
    email_id: 104,
    department: "OPS",
    title: "Check revised vessel arrival",
    priority: "high",
    status: "open",
    due_at: relative(-20),
    escalated: true,
    reference_no: "GSS-OPS-2026-00104",
    customer_name: "Bluewater Foods",
  },
  {
    id: 105,
    job_id: 105,
    email_id: 105,
    department: "DOCS",
    title: "Review shipping instructions",
    priority: "normal",
    status: "in_progress",
    due_at: relative(100),
    escalated: false,
    reference_no: "GSS-DOCS-2026-00105",
    customer_name: "Aster Exports",
  },
  {
    id: 106,
    job_id: 106,
    email_id: 106,
    department: "FIN",
    title: "Review payment confirmation",
    priority: "low",
    status: "open",
    due_at: relative(200),
    escalated: false,
    reference_no: "GSS-FIN-2026-00106",
    customer_name: "Cedar Trading",
  },
];
const emails: ReviewEmail[] = [
  {
    id: 201,
    from_addr: "shipping@aster.test",
    subject: "Help with documents and revised shipment",
    body_text:
      "Could you review our shipping documents and advise on the revised shipment? Please confirm which team can help.",
    received_at: relative(-18),
    status: "needs_review",
    confidence: 0.48,
  },
  {
    id: 202,
    from_addr: "logistics@harbor.test",
    subject: "Question about our latest shipment",
    body_text:
      "We have a question about our latest shipment. Can someone from your team contact us for more details?",
    received_at: relative(-42),
    status: "needs_review",
    confidence: 0.54,
  },
];
export async function startMocks() {
  if (!import.meta.env.DEV || import.meta.env.VITE_ENABLE_MOCKS === "false")
    return;
  try {
    const response = await fetch(baseUrl + "/openapi.json", {
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) return;
    const schema: { paths?: Record<string, unknown> } = await response.json();
    for (const path of ["/tasks", "/emails", "/stats/overview"])
      if (!schema.paths?.[path]) preview.add(path);
  } catch {
    return;
  }
  if (!preview.size) return;
  const endpoint = (path: string) =>
    new URL(baseUrl + path, location.origin).href;
  const handlers = [
    http.get(endpoint("/tasks"), ({ request }) => {
      const dept = new URL(request.url).searchParams.get("department");
      return HttpResponse.json(
        tasks.filter((task) => !dept || task.department === dept),
      );
    }),
    http.get(endpoint("/emails"), () => HttpResponse.json(emails)),
    http.get(endpoint("/stats/overview"), () =>
      HttpResponse.json({
        emails_processed: 48,
        pending: tasks.filter((t) => t.status !== "done").length,
        overdue: 1,
        needs_review: 2,
        average_response_minutes: 24,
        by_department: {
          SALES: 2,
          OPS: 1,
          DOCS: 1,
          FIN: 1,
          CUS: 0,
          EXC: 0,
          INFO: 0,
        },
      }),
    ),
  ].filter((_, index) =>
    preview.has(["/tasks", "/emails", "/stats/overview"][index]),
  );
  await setupWorker(...handlers).start({
    onUnhandledFrame: "bypass",
    quiet: true,
  });
}
