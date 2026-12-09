import { useState } from "react";
import { ArrowUpRight, Clock3, ShieldCheck } from "lucide-react";
import { departments } from "./api/contracts";
import { useTasks, useDrafts, useReview, useOverview } from "./api/hooks";
import { baseUrl, queryClient } from "./api/client";
import { useSession, setSession } from "./auth";
import { Heading, Modal, Preview, Priority, Stat, State } from "./components";
function DepartmentSelect({
  value,
  change,
}: {
  value: string;
  change: (value: string) => void;
}) {
  return (
    <label className="filter">
      Department
      <select value={value} onChange={(e) => change(e.target.value)}>
        <option value="">All departments</option>
        {departments.map((d) => (
          <option key={d}>{d}</option>
        ))}
      </select>
    </label>
  );
}
function dueLabel(date: string) {
  const minutes = Math.ceil((new Date(date).getTime() - Date.now()) / 60000);
  return minutes < 0
    ? Math.abs(minutes) + "m overdue"
    : minutes < 60
      ? "Due in " + minutes + "m"
      : "Due in " + Math.ceil(minutes / 60) + "h";
}
export function Boards({ branch = false }: { branch?: boolean }) {
  const session = useSession();
  const [department, setDepartment] = useState(
    branch ? "" : session?.user.department || "",
  );
  const query = useTasks(department);
  const tasks = query.data || [];
  return (
    <>
      <Heading
        title={branch ? "Branch screen" : "Department boards"}
        text={
          branch
            ? "A shared view of the work moving through GSS."
            : "A clear view of what needs attention, and what’s moving forward."
        }
      >
        <DepartmentSelect value={department} change={setDepartment} />
      </Heading>
      <Preview path="/tasks" />
      <div className="stats">
        <Stat
          label="Active work"
          value={tasks.filter((t) => t.status !== "done").length}
        />
        <Stat
          label="High priority"
          value={
            tasks.filter((t) => t.priority === "high" && t.status !== "done")
              .length
          }
        />
        <Stat
          label="Completed"
          value={tasks.filter((t) => t.status === "done").length}
        />
        <Stat
          label="Refresh interval"
          value="3 sec"
          hint="Updates automatically"
        />
      </div>
      <State
        loading={query.isPending}
        error={query.error}
        empty={!tasks.length}
        retry={() => {
          void query.refetch();
        }}
      >
        {branch ? (
          <div className="panel branch-table">
            <div className="table-row table-head">
              <span>Reference / customer</span>
              <span>Work</span>
              <span>Department</span>
              <span>Priority / due</span>
            </div>
            {tasks
              .filter((t) => t.status !== "done")
              .map((t) => (
                <div className="table-row" key={t.id}>
                  <div>
                    <strong>{t.reference_no}</strong>
                    <p>{t.customer_name}</p>
                  </div>
                  <div>
                    {t.title}
                    <p className="muted">{t.status.replace("_", " ")}</p>
                  </div>
                  <span className="tag">{t.department}</span>
                  <div>
                    <Priority value={t.priority} />
                    <p>{dueLabel(t.due_at)}</p>
                  </div>
                </div>
              ))}
          </div>
        ) : (
          <div className="board">
            {(["open", "in_progress", "done"] as const).map((status) => (
              <section className="column" key={status}>
                <header>
                  <h2>
                    {status === "open"
                      ? "To do"
                      : status === "in_progress"
                        ? "In progress"
                        : "Completed"}
                  </h2>
                  <span className="count">
                    {tasks.filter((t) => t.status === status).length}
                  </span>
                </header>
                {tasks
                  .filter((t) => t.status === status)
                  .map((t) => (
                    <article className="task-card" key={t.id}>
                      <div className="card-top">
                        <span className="reference">{t.reference_no}</span>
                        <Priority value={t.priority} />
                      </div>
                      <h3>{t.title}</h3>
                      <p>{t.customer_name}</p>
                      <footer>
                        <span className="tag">{t.department}</span>
                        <span className={t.escalated ? "overdue" : "muted"}>
                          <Clock3 size={13} />
                          {status === "done" ? "Completed" : dueLabel(t.due_at)}
                        </span>
                      </footer>
                      {t.escalated && (
                        <div className="escalation">
                          Escalated · needs attention
                        </div>
                      )}
                    </article>
                  ))}
                {!tasks.some((t) => t.status === status) && (
                  <p className="column-empty">No work in this column</p>
                )}
              </section>
            ))}
          </div>
        )}
      </State>
    </>
  );
}
export function Approvals() {
  const query = useDrafts();
  const [selected, select] = useState<number | null>(null);
  const draft = query.data?.find((d) => d.id === selected);
  return (
    <>
      <Heading
        title="Approvals"
        text="A human decision before every reply. Review the drafts waiting for attention."
      />
      <div className="notice">
        <ShieldCheck size={18} />
        Every outgoing email requires approval.
      </div>
      <State
        loading={query.isPending}
        error={query.error}
        empty={!query.data?.length}
        retry={() => {
          void query.refetch();
        }}
      >
        <div className="list">
          {query.data?.map((d) => (
            <article className="panel draft-card" key={d.id}>
              <div>
                <span className="tag">Pending approval</span>
                <h2>{d.subject || "Untitled draft"}</h2>
                <p>{(d.edited_body || d.body || "").slice(0, 180)}</p>
              </div>
              <button className="button secondary" onClick={() => select(d.id)}>
                View draft <ArrowUpRight size={16} />
              </button>
            </article>
          ))}
        </div>
      </State>
      {draft && (
        <Modal
          title={draft.subject || "Draft preview"}
          close={() => select(null)}
        >
          <p className="notice">
            Read-only preview · editing and approval controls will be added in
            the approvals task.
          </p>
          <p className="email-body">{draft.edited_body || draft.body}</p>
        </Modal>
      )}
    </>
  );
}
export function NeedsReview() {
  const query = useReview();
  const [selected, select] = useState<number | null>(null);
  const email = query.data?.find((e) => e.id === selected);
  return (
    <>
      <Heading
        title="Needs review"
        text="A little context from your team can help these emails find the right place."
      />
      <Preview path="/emails" />
      <State
        loading={query.isPending}
        error={query.error}
        empty={!query.data?.length}
        retry={() => {
          void query.refetch();
        }}
      >
        <div className="list">
          {query.data?.map((e) => (
            <article className="panel draft-card" key={e.id}>
              <div>
                <span className="tag">
                  Low confidence · {Math.round(e.confidence * 100)}%
                </span>
                <h2>{e.subject}</h2>
                <p>{e.from_addr}</p>
              </div>
              <button className="button secondary" onClick={() => select(e.id)}>
                View email <ArrowUpRight size={16} />
              </button>
            </article>
          ))}
        </div>
      </State>
      {email && (
        <Modal title={email.subject} close={() => select(null)}>
          <p className="muted">From {email.from_addr}</p>
          <p className="email-body">{email.body_text}</p>
          <p className="notice">
            Read-only preview · category correction controls are coming with the
            review workflow.
          </p>
        </Modal>
      )}
    </>
  );
}
export function Manager() {
  const query = useOverview();
  const data = query.data;
  return (
    <>
      <Heading
        title="Manager overview"
        text="See the pace of work across departments and where your team needs support."
      />
      <Preview path="/stats/overview" />
      <State
        loading={query.isPending}
        error={query.error}
        empty={!data}
        retry={() => {
          void query.refetch();
        }}
      >
        {data && (
          <>
            <div className="stats">
              <Stat label="Emails processed" value={data.emails_processed} />
              <Stat label="Pending work" value={data.pending} />
              <Stat label="Overdue" value={data.overdue} />
              <Stat
                label="Average response"
                value={data.average_response_minutes + " min"}
              />
            </div>
            <section className="panel department-summary">
              <h2>Active work by department</h2>
              {Object.entries(data.by_department).map(([dept, count]) => (
                <div className="department-row" key={dept}>
                  <strong>{dept}</strong>
                  <div className="bar-track">
                    <div
                      style={{
                        width:
                          Math.min(
                            100,
                            (count /
                              Math.max(
                                1,
                                ...Object.values(data.by_department),
                              )) *
                              100,
                          ) + "%",
                      }}
                    />
                  </div>
                  <span>{count}</span>
                </div>
              ))}
              <p className="muted">
                {data.needs_review} emails need a human review.
              </p>
            </section>
          </>
        )}
      </State>
    </>
  );
}
export function Settings() {
  const session = useSession();
  return (
    <>
      <Heading title="Settings" text="Your account and workspace connection." />
      <div className="settings-grid">
        <section className="panel">
          <h2>Your account</h2>
          <dl>
            <dt>Name</dt>
            <dd>{session?.user.name}</dd>
            <dt>Email</dt>
            <dd>{session?.user.email}</dd>
            <dt>Role</dt>
            <dd className="capitalize">{session?.user.role}</dd>
            <dt>Department</dt>
            <dd>{session?.user.department || "All departments"}</dd>
          </dl>
          <button
            className="button secondary"
            onClick={() => {
              setSession(null);
              queryClient.clear();
            }}
          >
            Sign out
          </button>
        </section>
        <section className="panel">
          <h2>Workspace</h2>
          <dl>
            <dt>API base URL</dt>
            <dd>{baseUrl}</dd>
            <dt>Boards and approvals</dt>
            <dd>Refresh every 3 seconds</dd>
            <dt>Session</dt>
            <dd>Stored in this browser tab</dd>
          </dl>
          <p className="muted">
            Preview data is labelled on screens whose backend routes are still
            being built. Login and approvals use the live API.
          </p>
        </section>
      </div>
    </>
  );
}
