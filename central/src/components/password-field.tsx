"use client";

import { useState } from "react";

/** With a button to see what is typed, so that it need not be typed twice. */
export function PasswordField({ label, name, autoComplete, hint }: {
  label: string; name: string; autoComplete: "current-password" | "new-password"; hint?: string;
}) {
  const [shown, setShown] = useState(false);
  return (
    <label>{label}
      <span className="password">
        <input name={name} type={shown ? "text" : "password"} autoComplete={autoComplete} required />
        <button type="button" className="quiet" onClick={() => setShown(!shown)}>{shown ? "Masquer" : "Afficher"}</button>
      </span>
      {hint && <small>{hint}</small>}
    </label>
  );
}
