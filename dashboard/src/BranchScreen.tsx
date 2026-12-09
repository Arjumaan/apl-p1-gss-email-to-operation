import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { useSession } from "./auth";
import { api, unwrap } from "./api/client";
import { useBranch, useOnline } from "./api/hooks";
import { DepartmentSelect, dueLabel } from "./pages";
import { Priority, State } from "./components";
export function BranchScreen() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const session = useSession();
  const online = useOnline();
  const query = useBranch(token);
  const [department, setDepartment] = useState("");
  const [fullscreenError, setFullscreenError] = useState("");
  const issue = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/branch-screen/token", {
          body: { department: department || null, hours: 24 },
        }),
      ),
  });
  const url = issue.data
    ? location.origin +
      "/branch-screen?token=" +
      encodeURIComponent(issue.data.token)
    : "";
  if (!token)
    return (
      <main className="display-setup">
        <p className="eyebrow">GSS OPERATIONS</p>
        <h1>Branch Screen</h1>
        <p>
          Create a read-only display link that works without login. Links expire
          after 24 hours.
        </p>
        {session && session.user.role !== "staff" ? (
          <>
            <DepartmentSelect value={department} change={setDepartment} />
            <button
              className="button"
              disabled={issue.isPending}
              onClick={() => issue.mutate()}
            >
              Create display link
            </button>
            {issue.error && (
              <p className="form-error" role="alert">
                {issue.error.message}
              </p>
            )}
            {url && (
              <div className="panel">
                <label>
                  Read-only display URL
                  <input
                    readOnly
                    value={url}
                    onFocus={(e) => e.currentTarget.select()}
                  />
                </label>
                <p>
                  Expires {new Date(issue.data!.expires_at).toLocaleString()}
                </p>
                <a className="button" href={url}>
                  Open display
                </a>
              </div>
            )}
          </>
        ) : (
          <p className="notice">
            Ask a manager or administrator for a read-only display link.
          </p>
        )}
        <Link className="button secondary" to={session ? "/boards" : "/login"}>
          {session ? "Back to workspace" : "Manager sign in"}
        </Link>
      </main>
    );
  const data = query.data;
  return (
    <div className="branch-display">
      <header className="branch-header">
        <div>
          <p className="eyebrow">GSS OPERATIONS · LIVE</p>
          <h1>{data?.department || "All departments"}</h1>
          <p>Updates every 3 seconds · Completed today uses UTC</p>
        </div>
        <button
          className="button secondary"
          onClick={() => {
            const action = document.fullscreenElement
              ? document.exitFullscreen()
              : document.documentElement.requestFullscreen();
            void action.catch(() =>
              setFullscreenError(
                "Fullscreen is unavailable. You can maximize this browser window.",
              ),
            );
          }}
        >
          Toggle fullscreen
        </button>
      </header>
      {(!online || query.isError) && (
        <div className="connection-banner" role="alert">
          {!online
            ? "Connection lost. Display may be out of date."
            : query.error?.message}
          <button
            onClick={() => {
              void query.refetch();
            }}
          >
            Retry
          </button>
        </div>
      )}
      {fullscreenError && <p role="alert">{fullscreenError}</p>}
      <State
        loading={query.isPending}
        error={data ? null : query.error}
        empty={!data}
        retry={() => {
          void query.refetch();
        }}
      >
        {data && (
          <div className="branch-groups">
            {(
              [
                { key: "urgent", label: "Urgent" },
                { key: "pending", label: "Pending" },
                { key: "completed_today", label: "Completed today" },
              ] as const
            ).map((group) => (
              <section className={"branch-group " + group.key} key={group.key}>
                <h2>
                  {group.label}
                  <span>{data[group.key].length}</span>
                </h2>
                {data[group.key].map((task) => (
                  <article key={task.id}>
                    <p className="branch-reference">
                      {task.reference_no || "No reference"} · {task.department}
                    </p>
                    <h3>{task.title}</h3>
                    <div>
                      <Priority value={task.priority || "normal"} />
                      <span>
                        {group.key === "completed_today"
                          ? "Completed " +
                            (task.completed_at
                              ? new Date(task.completed_at).toLocaleTimeString()
                              : "")
                          : dueLabel(
                              task.due_at,
                              new Date(data.as_of).getTime(),
                            )}
                      </span>
                    </div>
                  </article>
                ))}
                {!data[group.key].length && (
                  <p className="branch-empty">All clear</p>
                )}
              </section>
            ))}
          </div>
        )}
      </State>
      <footer>
        Last updated {data ? new Date(data.as_of).toLocaleTimeString() : "—"} ·
        Read-only display
      </footer>
    </div>
  );
}
