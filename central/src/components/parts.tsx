import type { ReactNode } from "react";

export const Card = ({ title, children, note }: { title?: string; children: ReactNode; note?: string }) => (
  <section className="card">
    {title && <h2>{title}</h2>}
    {note && <p className="note">{note}</p>}
    {children}
  </section>
);

export const Tile = ({ label, value, note }: { label: string; value: string; note?: string }) => (
  <div className="tile"><span>{label}</span><strong>{value}</strong>{note && <small>{note}</small>}</div>
);

export const Field = ({ label, name, type = "text", ...more }: { label: string; name: string; type?: string } & React.InputHTMLAttributes<HTMLInputElement>) => (
  <label>{label}<input name={name} type={type} {...more} /></label>
);

export function Table({ head, rows, empty }: { head: string[]; rows: { key: string; cells: ReactNode[] }[]; empty: string }) {
  if (!rows.length) return <p className="note">{empty}</p>;
  return (
    <div className="scroll">
      <table>
        <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((r) => <tr key={r.key}>{r.cells.map((c, i) => <td key={i}>{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

/** Never colour alone: the text says it too. */
export const Badge = ({ kind, children }: { kind: "ok" | "warn" | "bad" | "plain"; children: ReactNode }) => (
  <span className={`badge ${kind}`}>{children}</span>
);

export const PERIODS = [30, 90, 365];
export const period = (value: unknown) => (PERIODS.includes(Number(value)) ? Number(value) : 90);

export const Periods = ({ days, path }: { days: number; path: string }) => (
  <p className="periods">
    {PERIODS.map((d) => <a key={d} href={`${path}?jours=${d}`} aria-current={d === days ? "true" : undefined}>{d === 365 ? "1 an" : `${d} jours`}</a>)}
  </p>
);
