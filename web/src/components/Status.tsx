// Loading, error and "nothing found" boxes.
import type { ReactNode } from "react";

export function Loading({ text = "Loading…" }: { text?: string }) {
  return (
    <div className="status" role="status">
      <span className="spinner" aria-hidden="true" /> {text}
    </div>
  );
}

export function ErrorBox({ message }: { message: string }) {
  return (
    <div className="status status-error" role="alert">
      <strong>Oops.</strong> {message}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {children}
    </div>
  );
}
