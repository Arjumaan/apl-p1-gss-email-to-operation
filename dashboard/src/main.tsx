import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import "./style.css";

async function checkHealth(): Promise<boolean> {
  const response = await fetch("/health");
  if (!response.ok) throw new Error("Health check failed");
  const body: unknown = await response.json();
  return typeof body === "object" && body !== null && "status" in body && body.status === "ok";
}

function Dashboard() {
  const health = useQuery({ queryKey: ["health"], queryFn: checkHealth, refetchInterval: 15_000 });
  const online = health.isSuccess && health.data;
  const label = health.isPending ? "Checking connection…" : online ? "Connected" : "Unavailable";
  return (
    <main className="mx-auto max-w-4xl px-6 py-16 sm:py-24">
      <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">GSS Operations</h1>
      <section className="mt-10 flex items-center justify-between rounded-lg border border-slate-200 bg-white p-6">
        <h2 className="font-medium">Operations API</h2>
        <p role="status" className="flex items-center gap-2 text-sm">
          <span className={`h-2 w-2 rounded-full ${online ? "bg-teal-600" : "bg-amber-500"}`} />
          {label}
        </p>
      </section>
    </main>
  );
}

const client = new QueryClient();
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}><Dashboard /></QueryClientProvider>,
);
