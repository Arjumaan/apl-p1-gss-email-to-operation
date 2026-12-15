import { useState } from "react";
import { categories, type Category } from "./api/contracts";
import { useEmail, useCorrection } from "./api/hooks";
import { Modal, Priority, State } from "./components";
import { formatDate } from "./dates";
export function CategoryPicker({
  id,
  current,
  review = false,
}: {
  id: number;
  current: Category | null;
  review?: boolean;
}) {
  const [choice, setChoice] = useState<Category | "">("");
  const mutation = useCorrection(id);
  return (
    <form
      className="category-picker"
      onSubmit={(event) => {
        event.preventDefault();
        if (choice) mutation.mutate(choice);
      }}
    >
      <label>
        {review ? "Choose a category" : "Wrong category?"}
        <select
          required
          value={choice}
          onChange={(e) => setChoice(e.target.value as Category)}
        >
          <option value="">
            {current ? "Currently " + current : "Select category"}
          </option>
          {categories.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </label>
      <p className="muted">
        Saves your correction and resumes processing. A pending reply will be
        regenerated; its edits will be cleared.
      </p>
      <button
        className="button secondary"
        disabled={!choice || mutation.isPending}
        type="submit"
      >
        {mutation.isPending
          ? "Processing…"
          : review
            ? "Save and process"
            : "Correct category"}
      </button>
      {mutation.error && (
        <p className="form-error" role="alert">
          {mutation.error.message}
        </p>
      )}
      {mutation.data && (
        <p className="notice" role="status">
          {mutation.data.status === "needs_review"
            ? "Category saved. AI extraction or drafting still needs review; you can retry processing."
            : "Category saved and pipeline resumed."}
        </p>
      )}
    </form>
  );
}
export function EmailDrawer({ id, close }: { id: number; close: () => void }) {
  const query = useEmail(id);
  const email = query.data;
  const classification = email?.classification;
  return (
    <Modal title={email?.subject || "Email details"} close={close} drawer>
      <State
        loading={query.isPending}
        error={query.error}
        empty={!email}
        retry={() => {
          void query.refetch();
        }}
      >
        {email && (
          <>
            <section>
              <p className="eyebrow">ORIGINAL EMAIL</p>
              <p>
                <strong>From:</strong> {email.from_addr}
              </p>
              <p>
                <strong>Mailbox:</strong> {email.mailbox_address}
              </p>
              <p>
                <strong>Received:</strong>{" "}
                {email.received_at
                  ? formatDate(email.received_at)
                  : "Not recorded"}
              </p>
              <p className="email-body">
                {email.body_text || "(No text body)"}
              </p>
              {!!email.attachment_names?.length && (
                <p>Attachments: {email.attachment_names.join(", ")}</p>
              )}
            </section>
            <section className="detail-section">
              <h3>AI understanding</h3>
              <dl>
                <dt>AI category</dt>
                <dd>{classification?.category || "Uncertain"}</dd>
                <dt>Human correction</dt>
                <dd>{classification?.corrected_category || "None"}</dd>
                <dt>Urgency</dt>
                <dd>
                  <Priority value={classification?.urgency || "normal"} />
                </dd>
                <dt>Confidence</dt>
                <dd>
                  {classification?.confidence == null
                    ? "Unavailable"
                    : Math.round(classification.confidence * 100) + "%"}
                </dd>
                <dt>Reference</dt>
                <dd>{email.job?.reference_no || "Not assigned"}</dd>
                <dt>Summary</dt>
                <dd>{classification?.summary || "Unavailable"}</dd>
              </dl>
              <h3>Extracted fields</h3>
              {Object.entries(classification?.extracted || {}).length ? (
                <dl>
                  {Object.entries(classification?.extracted || {}).map(
                    ([key, value]) => (
                      <div className="field-pair" key={key}>
                        <dt>{key.replaceAll("_", " ")}</dt>
                        <dd>
                          {value == null
                            ? "—"
                            : typeof value === "string"
                              ? value
                              : JSON.stringify(value)}
                        </dd>
                      </div>
                    ),
                  )}
                </dl>
              ) : (
                <p className="muted">No quotation fields extracted.</p>
              )}
            </section>
            <section className="detail-section">
              <h3>Reply draft · {email.draft?.status || "none"}</h3>
              <p className="email-body">
                {email.draft?.edited_body ??
                  email.draft?.body ??
                  "No reply draft."}
              </p>
            </section>
            {email.error_detail && (
              <p className="form-error">{email.error_detail}</p>
            )}
            {email.draft?.status === "approved" ||
            email.draft?.status === "sent" ? (
              <p className="notice">
                Approved or sent replies are protected from category changes.
              </p>
            ) : (
              <CategoryPicker
                id={id}
                current={email.category ?? null}
                review={email.status === "needs_review"}
              />
            )}
          </>
        )}
      </State>
    </Modal>
  );
}
