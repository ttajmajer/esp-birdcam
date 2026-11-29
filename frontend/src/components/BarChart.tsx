import { useState } from "react";
import { t } from "../i18n";

export type Bar = { key: string; label: string; value: number; tip?: string };

/** Vertical bars of a single series (e.g. visits by hour). No legend: the title names the series. */
export function ColumnChart({ bars, height = 180, unit = t("visits") }: { bars: Bar[]; height?: number; unit?: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...bars.map((b) => b.value));
  const ticks = [0, Math.ceil(max / 2), max];
  return (
    <div className="colchart" style={{ height }} onMouseLeave={() => setHover(null)}>
      <div className="yaxis">
        {ticks
          .slice()
          .reverse()
          .map((t) => (
            <span key={t}>{t}</span>
          ))}
      </div>
      <div className="plot">
        {ticks.map((t) => (
          <div key={t} className="grid-line" style={{ bottom: `${(t / max) * 100}%` }} />
        ))}
        <div className="cols">
          {bars.map((b, i) => (
            <div key={b.key} className="col-hit" onMouseEnter={() => setHover(i)}>
              <div className={`col ${hover === i ? "hl" : ""}`} style={{ height: `${(b.value / max) * 100}%` }} />
              <span className="xlab">{b.label}</span>
            </div>
          ))}
        </div>
        {hover != null && (
          <div className="tip" style={{ left: `${((hover + 0.5) / bars.length) * 100}%` }}>
            <strong>{bars[hover].tip ?? bars[hover].label}</strong>
            <br />
            {bars[hover].value} {unit}
          </div>
        )}
      </div>
    </div>
  );
}

/** Horizontal bars of a single series with labels (species ranking). */
export function HBarChart({ bars, unit = t("visits") }: { bars: Bar[]; unit?: string }) {
  const max = Math.max(1, ...bars.map((b) => b.value));
  return (
    <ul className="hbars">
      {bars.map((b) => (
        <li key={b.key} title={`${b.label}: ${b.value} ${unit}`}>
          <span className="lbl">{b.label}</span>
          <span className="track">
            <span className="fill" style={{ width: `${(b.value / max) * 100}%` }} />
          </span>
          <span className="val">{b.value}</span>
        </li>
      ))}
    </ul>
  );
}
