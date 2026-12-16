"use client";

import { startTransition, useActionState, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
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
  const form = useRef<HTMLFormElement>(null);
  const problem = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (answer.problem) problem.current?.scrollIntoView({ block: "nearest" });
    else if (answer.done) form.current?.reset();
  }, [answer]);

  /** Not left to the browser: React would empty the fields, also after a mistake. */
  function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setCopied(false);
    if (confirm && !window.confirm(confirm)) return;
    const data = new FormData(event.currentTarget);
    startTransition(() => run(data));
  }

  return (
    <form ref={form} action={run} onSubmit={send} className={inline ? "inline" : "form"}>
      {answer.problem && !busy && (
        <div ref={problem} role="alert" className="problem"><span aria-hidden>!</span><strong>{answer.problem}</strong></div>
      )}
      {children}
      <button className={kind} disabled={busy}>{busy ? "Un instant…" : submit}</button>
      <div aria-live="polite">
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
