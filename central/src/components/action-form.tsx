"use client";

import { useActionState, useState, type ReactNode } from "react";
import type { Answer } from "@/lib/action.ts";

/** A form that shows what its action answers. `confirm` asks before an action that cannot be undone. */
export function ActionForm({ action, submit, children, confirm, kind = "primary", inline = false }: {
  action: (previous: Answer, form: FormData) => Promise<Answer>;
  submit: string;
  children?: ReactNode;
  confirm?: string;
  kind?: "primary" | "quiet" | "danger";
  inline?: boolean;
}) {
  const [answer, run, busy] = useActionState(action, {});
  const [copied, setCopied] = useState(false);
  return (
    <form action={run} className={inline ? "inline" : "form"}
      onSubmit={(event) => { setCopied(false); if (confirm && !window.confirm(confirm)) event.preventDefault(); }}>
      {children}
      <button className={kind} disabled={busy}>{busy ? "Un instant…" : submit}</button>
      <div aria-live="polite">
        {answer.problem && <p className="problem">{answer.problem}</p>}
        {answer.done && <p className="done">{answer.done}</p>}
        {answer.secret && (
          <p className="secret">
            <code>{answer.secret}</code>
            <button type="button" className="quiet"
              onClick={async () => { await navigator.clipboard.writeText(answer.secret!); setCopied(true); }}>
              {copied ? "Copié" : "Copier"}
            </button>
          </p>
        )}
      </div>
    </form>
  );
}
