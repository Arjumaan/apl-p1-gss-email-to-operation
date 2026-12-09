import type { ReactNode } from "react";
import { useEffect, useRef } from "react";
import { AlertCircle, Inbox, X } from "lucide-react";
import { isPreview } from "./mocks/status";
export function Preview({ path }: { path: string }) {
  return isPreview(path) ? (
    <div className="preview">
      Preview data · This API route is being built. All examples are synthetic.
    </div>
  ) : null;
}
export function State({
  loading,
  error,
  empty,
  retry,
  children,
}: {
  loading: boolean;
  error: Error | null;
  empty: boolean;
  retry: () => void;
  children: ReactNode;
}) {
  if (loading)
    return (
      <div className="state" role="status">
        Loading your workspace…
      </div>
    );
  if (error)
    return (
      <div className="state" role="alert">
        <AlertCircle size={28} />
        <h3>We couldn’t load this view</h3>
        <p>{error.message}</p>
        <button className="button secondary" onClick={retry}>
          Try again
        </button>
      </div>
    );
  if (empty)
    return (
      <div className="state">
        <Inbox size={32} />
        <h3>All clear for now</h3>
        <p>New work will appear here automatically.</p>
      </div>
    );
  return children;
}
export function Modal({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} onCancel={close} aria-labelledby="dialog-title">
      <header>
        <h2 id="dialog-title">{title}</h2>
        <button
          className="icon-button"
          onClick={close}
          aria-label="Close details"
        >
          <X />
        </button>
      </header>
      <div className="dialog-content">{children}</div>
    </dialog>
  );
}
export function Priority({ value }: { value: string }) {
  return (
    <span className={"badge priority-" + value}>
      <span className="dot" />
      {value}
    </span>
  );
}
export function Stat({
  label,
  value,
  hint,
}: {
  label: string;
  value: string | number;
  hint?: string;
}) {
  return (
    <div className="stat">
      <span>{label}</span>
      <strong>{value}</strong>
      {hint && <small>{hint}</small>}
    </div>
  );
}
export function Heading({
  title,
  text,
  children,
}: {
  title: string;
  text: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <p className="eyebrow">YOUR OPERATIONS, CONNECTED</p>
        <h1>{title}</h1>
        <p>{text}</p>
      </div>
      {children}
    </div>
  );
}
