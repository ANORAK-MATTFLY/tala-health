"use client";

import { useState } from "react";
import type { Week } from "@/lib/analytics.ts";

const day = (iso: string) => new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short", timeZone: "UTC" });

/** 0 and one or two round numbers up to the highest column. */
function ticks(highest: number): number[] {
  const size = 10 ** Math.floor(Math.log10(Math.max(highest, 1)));
  const step = [1, 2, 5, 10].map((n) => n * size).find((s) => highest <= s * 2) ?? size * 10;
  return [0, step, step * 2].filter((t) => Number.isInteger(t) && (t === 0 || t - step < Math.max(highest, 1)));
}

export function WeeklyChart({ weeks }: { weeks: Week[] }) {
  const [shown, setShown] = useState<number | null>(null);
  const marks = ticks(Math.max(...weeks.map((w) => w.exams)));
  const top = marks.at(-1)!;
  const labelled = Math.ceil(weeks.length / 6);
  const week = shown === null ? null : weeks[shown];
  return (
    <figure className="chart">
      <div className="plot">
        {marks.map((t) => <div key={t} className="tick" style={{ bottom: `${(100 * t) / top}%` }}><span>{t.toLocaleString("fr-FR")}</span></div>)}
        <div className="columns" onPointerLeave={() => setShown(null)}>
          {weeks.map((w, i) => (
            <button key={w.start} type="button" className="slot" aria-label={`Semaine du ${day(w.start)} : ${w.exams} examens`}
              onPointerEnter={() => setShown(i)} onFocus={() => setShown(i)} onBlur={() => setShown(null)}>
              <span className="column" style={{ height: `${(100 * w.exams) / top}%` }} />
            </button>
          ))}
        </div>
        {week && (
          <div className="tooltip" style={{ left: `${(100 * (shown! + 0.5)) / weeks.length}%` }}>
            <strong>{week.exams.toLocaleString("fr-FR")}</strong> examen{week.exams > 1 ? "s" : ""}<br />semaine du {day(week.start)}
          </div>
        )}
      </div>
      <div className="weeks" aria-hidden>
        {weeks.map((w, i) => <span key={w.start}>{(weeks.length - 1 - i) % labelled === 0 ? day(w.start) : ""}</span>)}
      </div>
    </figure>
  );
}
