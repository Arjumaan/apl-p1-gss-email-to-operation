import { useState } from "react";
import { Clock3 } from "lucide-react";
import { departments, type Task, type EmailSummary } from "./api/contracts";
import { formatDate } from "./dates";
import {
  useTasks,
  useReview,
  useOverview,
  useTaskUpdate,
  useSettings,
  useClock,
  useBoardEmails,
} from "./api/hooks";
import { Heading, Priority, Stat, State } from "./components";
import { EmailDrawer, CategoryPicker } from "./EmailDrawer";
export function DepartmentSelect({
  value,
  change,
}: {
  value: string;
  change: (value: string) => void;
}) {
  return (
    <label className="filter">
      Department
      <select
        aria-label="Department"
        value={value}
        onChange={(e) => change(e.target.value)}
      >
        <option value="">All departments</option>
        {departments.map((d) => (
          <option key={d}>{d}</option>
        ))}
      </select>
    </label>
  );
}
export function dueLabel(date: string | null | undefined, now: number) {
  if (!date) return "No due time";
  const difference = new Date(date).getTime() - now;
  const minutes = Math.ceil(Math.abs(difference) / 60000);
  return difference < 0
    ? minutes + "m overdue"
    : minutes < 60
      ? "Due in " + minutes + "m"
      : "Due in " + Math.ceil(minutes / 60) + "h";
}
function TaskCard({
  task,
  email,
  open,
}: {
  task: Task;
  email?: EmailSummary;
  open: (id: number) => void;
}) {
  const update = useTaskUpdate(task.id);
  const now = useClock();
  const overdue =
    task.status !== "done" &&
    !!task.due_at &&
    new Date(task.due_at).getTime() < now;
  return (
    <article className="task-card" data-testid="task-card">
      <div className="card-top">
        <span className="reference">{task.reference_no || "No reference"}</span>
        <Priority value={task.priority || "normal"} />
      </div>
      <button
        className="card-open"
        disabled={!task.email_id}
        onClick={() => task.email_id && open(task.email_id)}
      >
        <h3>{task.title || "Untitled task"}</h3>
      </button>
      <p>{task.customer_name || "Customer not recorded"}</p>
      <p className="task-understanding">
        <span className="capitalize">
          {email?.category ||
            (task.email_id ? "Category unavailable" : "Quotation follow-up")}
        </span>
        <span>
          {email?.confidence == null
            ? "AI confidence unavailable"
            : `AI confidence ${Math.round(email.confidence * 100)}%`}
        </span>
      </p>
      <footer>
        <span className="tag">{task.department}</span>
        <span className={overdue ? "badge overdue-badge" : "muted"}>
          <Clock3 size={13} />
          {task.status === "done" ? "Completed" : dueLabel(task.due_at, now)}
        </span>
      </footer>
      {task.due_at && <p className="due-exact">{formatDate(task.due_at)}</p>}
      {task.escalated && (
        <p className="escalation">Escalated · needs attention</p>
      )}
      {task.status !== "done" && (
        <div className="actions">
          {task.status === "open" && (
            <button
              className="button secondary"
              disabled={update.isPending}
              onClick={() => update.mutate("in_progress")}
            >
              Start
            </button>
          )}
          <button
            className="button"
            disabled={update.isPending}
            onClick={() => update.mutate("done")}
          >
            Done
          </button>
        </div>
      )}
      {update.error && (
        <p role="alert" className="form-error">
          {update.error.message}
        </p>
      )}
    </article>
  );
}
export function Boards() {
  const [department, setDepartment] = useState("");
  const [selected, select] = useState<number | null>(null);
  const query = useTasks(department);
  const emails = useBoardEmails();
  const now = useClock();
  const byId = new Map(emails.data?.map((email) => [email.id, email]));
  const tasks = query.data || [];
  return (
    <>
      <Heading
        title="Department boards"
        text="Live work across the team. Open a card to see the email and AI understanding."
      >
        <DepartmentSelect value={department} change={setDepartment} />
      </Heading>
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
          label="Overdue"
          value={
            tasks.filter(
              (task) =>
                task.status !== "done" &&
                task.due_at &&
                new Date(task.due_at).getTime() < now,
            ).length
          }
        />
        <Stat
          label="Needs Review"
          value={
            emails.data
              ? emails.data.filter((email) => email.status === "needs_review")
                  .length
              : "—"
          }
          hint="All inboxes"
        />
      </div>
      {emails.error && (
        <p role="alert" className="form-error">
          Email metadata unavailable: {emails.error.message}
        </p>
      )}
      <State
        loading={query.isPending}
        error={query.error}
        empty={!tasks.length}
        retry={() => {
          void query.refetch();
        }}
      >
        <div className="board">
          {(["open", "in_progress", "done"] as const).map((status) => (
            <section className="column" key={status}>
              <header>
                <h2>
                  {status === "open"
                    ? "Open"
                    : status === "in_progress"
                      ? "In progress"
                      : "Done"}
                </h2>
                <span className="count">
                  {tasks.filter((t) => t.status === status).length}
                </span>
              </header>
              {tasks
                .filter((t) => t.status === status)
                .map((task) => (
                  <TaskCard
                    key={task.id}
                    task={task}
                    email={task.email_id ? byId.get(task.email_id) : undefined}
                    open={select}
                  />
                ))}
              {!tasks.some((t) => t.status === status) && (
                <p className="column-empty">No work in this column</p>
              )}
            </section>
          ))}
        </div>
      </State>
      {selected !== null && (
        <EmailDrawer key={selected} id={selected} close={() => select(null)} />
      )}
    </>
  );
}
export function NeedsReview() {
  const query = useReview();
  const [selected, select] = useState<number | null>(null);
  return (
    <>
      <Heading
        title="Needs review"
        text="Choose the right category and resume processing. Your correction is recorded."
      />
      <State
        loading={query.isPending}
        error={query.error}
        empty={!query.data?.length}
        retry={() => {
          void query.refetch();
        }}
      >
        <div className="list">
          {query.data?.map((email) => (
            <article className="panel review-card" key={email.id}>
              <button className="card-open" onClick={() => select(email.id)}>
                <h2>{email.subject || "No subject"}</h2>
              </button>
              <p>
                {email.from_addr} ·{" "}
                {email.confidence == null
                  ? "AI could not classify"
                  : Math.round(email.confidence * 100) + "% confidence"}
              </p>
              <CategoryPicker
                id={email.id}
                current={email.category ?? null}
                review
              />
            </article>
          ))}
        </div>
      </State>
      {selected !== null && (
        <EmailDrawer key={selected} id={selected} close={() => select(null)} />
      )}
    </>
  );
}
export function Manager() {
  const now = useClock();
  const query = useOverview();
  const data = query.data;
  const [selected, select] = useState<number | null>(null);
  return (
    <>
      <Heading
        title="Manager overview"
        text="Live workload, response times, and work that needs attention."
      />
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
              <Stat label="Overdue tasks" value={data.overdue} />
              <Stat label="Needs review" value={data.needs_review} />
              <Stat
                label="Average response"
                value={
                  data.average_response_minutes == null
                    ? "—"
                    : data.average_response_minutes + " min"
                }
                hint="Received to sent; sent replies only"
              />
            </div>
            <section className="panel department-summary">
              <h2>Active work by department</h2>
              {Object.entries(data.by_department).map(([dept, count]) => (
                <div className="department-row" key={dept}>
                  <strong>{dept}</strong>
                  <svg
                    viewBox="0 0 500 24"
                    role="img"
                    aria-label={dept + ": " + count + " active tasks"}
                  >
                    <rect width="500" height="24" rx="8" fill="#e8eee2" />
                    <rect
                      width={
                        (count /
                          Math.max(1, ...Object.values(data.by_department))) *
                        500
                      }
                      height="24"
                      rx="8"
                      fill="#3a7353"
                    />
                  </svg>
                  <span>{count}</span>
                </div>
              ))}
            </section>
            <section className="panel overdue-panel">
              <h2>Overdue tasks</h2>
              {data.overdue_tasks.length ? (
                <ul>
                  {data.overdue_tasks.map((task) => (
                    <li key={task.id}>
                      <button
                        className="card-open"
                        disabled={!task.email_id}
                        onClick={() => task.email_id && select(task.email_id)}
                      >
                        {task.reference_no} · {task.title}
                      </button>
                      <span className="badge overdue-badge">
                        {dueLabel(task.due_at, now)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted">No overdue tasks.</p>
              )}
            </section>
          </>
        )}
      </State>
      {selected !== null && (
        <EmailDrawer key={selected} id={selected} close={() => select(null)} />
      )}
    </>
  );
}
export function Settings() {
  const query = useSettings();
  const data = query.data;
  return (
    <>
      <Heading
        title="Settings"
        text="Read-only configuration mockup. Changes to these settings are not available in this MVP."
      />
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
            <div className="settings-grid">
              <section className="panel">
                <h2>Mailboxes</h2>
                {data.mailboxes.map((mailbox) => (
                  <div className="config-row" key={mailbox.address}>
                    <strong>{mailbox.address}</strong>
                    <span>
                      {mailbox.department_hint} ·{" "}
                      {mailbox.active ? "Active" : "Inactive"}
                    </span>
                  </div>
                ))}
              </section>
              <section className="panel">
                <h2>Categories and routing</h2>
                {Object.entries(data.categories).map(([category, dept]) => (
                  <div className="config-row" key={category}>
                    <span className="capitalize">{category}</span>
                    <strong>{dept}</strong>
                  </div>
                ))}
              </section>
              <section className="panel">
                <h2>Reference format</h2>
                <p className="reference-format">{data.reference_format}</p>
                <p className="muted">Sequence per department, per year.</p>
              </section>
              <section className="panel">
                <h2>Demo clock</h2>
                <p className="reference-format">{data.demo_time_scale}×</p>
                <p className="muted">
                  SLA and follow-up intervals are divided by this scale.
                </p>
              </section>
            </div>
            <section className="panel sla-panel">
              <h2>SLA rules</h2>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Category</th>
                      <th>Priority</th>
                      <th>Due (minutes)</th>
                      <th>Escalate after overdue (minutes)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.sla_rules.map((rule) => (
                      <tr key={rule.category + rule.priority}>
                        <td className="capitalize">{rule.category}</td>
                        <td>
                          <Priority value={rule.priority} />
                        </td>
                        <td>{rule.due_minutes}</td>
                        <td>{rule.escalate_after_minutes}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="muted">
                Information emails create no task. Low urgency uses the normal
                SLA.
              </p>
            </section>
          </>
        )}
      </State>
    </>
  );
}
