import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { api, ApiError, unwrap } from "./api/client";
import type { Draft } from "./api/contracts";
import { refresh, useDrafts, useEmail } from "./api/hooks";
import { Heading, State } from "./components";
type Action = "approve" | "retry" | "reject" | "save";
function ApprovalCard({
  draft,
  notify,
}: {
  draft: Draft;
  notify: (id: number, message: string) => void;
}) {
  const original = useEmail(draft.email_id);
  const [editing, setEditing] = useState(false);
  const [body, setBody] = useState("");
  const mutation = useMutation({
    mutationFn: async (action: Action) => {
      const params = { path: { draft_id: draft.id } };
      if (action === "save")
        return unwrap(
          await api.PATCH("/drafts/{draft_id}", {
            params,
            body: { edited_body: body },
          }),
        );
      if (action === "reject")
        return unwrap(await api.POST("/drafts/{draft_id}/reject", { params }));
      if (action === "retry")
        return unwrap(
          await api.POST("/drafts/{draft_id}/retry-send", { params }),
        );
      return unwrap(await api.POST("/drafts/{draft_id}/approve", { params }));
    },
    onSuccess: (result, action) => {
      if (action === "save") {
        setEditing(false);
        notify(draft.id, "Changes saved. Ready for approval.");
      } else if (result.status === "sent")
        notify(draft.id, "Reply sent successfully.");
      else if (result.status === "rejected")
        notify(draft.id, "Draft rejected. No reply was sent.");
      else notify(draft.id, "Approved. Waiting for delivery confirmation.");
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 502)
        notify(
          draft.id,
          "Approval saved, but delivery was not confirmed. Check the current status below, then use Retry send.",
        );
    },
    onSettled: refresh,
  });
  const disabled = mutation.isPending;
  return (
    <article className="panel approval-item" data-testid="approval-card">
      <header>
        <div>
          <span className="tag">
            {draft.status === "approved"
              ? "Approved · awaiting delivery"
              : "Pending approval"}
          </span>
          <h2>{draft.subject || "Untitled draft"}</h2>
        </div>
      </header>
      <div className="approval-comparison">
        <section>
          <p className="eyebrow">ORIGINAL EMAIL</p>
          {original.isPending ? (
            <p>Loading original email…</p>
          ) : original.error ? (
            <div role="alert">
              <p>{original.error.message}</p>
              <button
                className="button secondary"
                onClick={() => {
                  void original.refetch();
                }}
              >
                Retry original email
              </button>
            </div>
          ) : (
            <>
              <p>
                <strong>{original.data?.from_addr}</strong>
              </p>
              <h3>{original.data?.subject}</h3>
              <p className="email-body">
                {original.data?.body_text || "(No text body)"}
              </p>
            </>
          )}
        </section>
        <section>
          <p className="eyebrow">REPLY DRAFT</p>
          {editing ? (
            <label className="edit-label">
              Reply body
              <textarea
                aria-label="Reply body"
                rows={12}
                value={body}
                onChange={(e) => setBody(e.target.value)}
                disabled={disabled || draft.status !== "pending"}
              />
            </label>
          ) : (
            <p className="email-body">
              {draft.edited_body ?? draft.body ?? ""}
            </p>
          )}
        </section>
      </div>
      {mutation.error && (
        <p className="form-error" role="alert">
          {mutation.error instanceof ApiError && mutation.error.status === 502
            ? "Send service unavailable (502). Your approval is saved. Check delivery status and use Retry send."
            : mutation.error.message}
        </p>
      )}
      <div className="actions">
        {draft.status === "pending" &&
          (editing ? (
            <>
              <button
                className="button"
                disabled={disabled || !body.trim()}
                onClick={() => mutation.mutate("save")}
              >
                Save changes
              </button>
              <button
                className="button secondary"
                disabled={disabled}
                onClick={() => setEditing(false)}
              >
                Cancel edit
              </button>
            </>
          ) : (
            <>
              <button
                className="button"
                disabled={disabled || original.isPending || !!original.error}
                onClick={() => mutation.mutate("approve")}
              >
                {disabled ? "Working…" : "Approve and Send"}
              </button>
              <button
                className="button secondary"
                disabled={disabled}
                onClick={() => {
                  setBody(draft.edited_body ?? draft.body ?? "");
                  setEditing(true);
                }}
              >
                Edit
              </button>
              <button
                className="button danger"
                disabled={disabled}
                onClick={() => mutation.mutate("reject")}
              >
                Reject
              </button>
            </>
          ))}
        {draft.status === "approved" && (
          <button
            className="button"
            disabled={disabled}
            onClick={() => mutation.mutate("retry")}
          >
            {disabled ? "Retrying…" : "Retry send"}
          </button>
        )}
      </div>
    </article>
  );
}
export function Approvals() {
  const query = useDrafts();
  const [notice, setNotice] = useState<{ id: number; message: string } | null>(
    null,
  );
  const drafts = (query.data || []).filter(
    (d) => d.status === "pending" || d.status === "approved",
  );
  const tracked = notice && query.data?.find((d) => d.id === notice.id);
  const message =
    tracked?.status === "sent" ? "Reply sent successfully." : notice?.message;
  return (
    <>
      <Heading
        title="Approvals"
        text="Read the original, refine the reply, and approve the send."
      />
      <div className="notice">
        <ShieldCheck size={18} />
        Every outgoing email requires a human approval.
      </div>
      {message && (
        <div className="notice confirmation" role="status">
          {message}
        </div>
      )}
      <State
        loading={query.isPending}
        error={query.error}
        empty={!drafts.length}
        retry={() => {
          void query.refetch();
        }}
      >
        <div className="list">
          {drafts.map((draft) => (
            <ApprovalCard
              key={draft.id}
              draft={draft}
              notify={(id, message) => setNotice({ id, message })}
            />
          ))}
        </div>
      </State>
    </>
  );
}
