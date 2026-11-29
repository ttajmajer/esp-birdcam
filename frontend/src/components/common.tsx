import { useEffect, useState } from "react";
import type { Photo, Visit, VisitStatus } from "../api";
import { pct } from "../api";
import { useSpecies } from "../species";
import { t } from "../i18n";

const STATUS: Record<VisitStatus, { label: string; cls: string }> = {
  processing: { label: "analyzing…", cls: "st-muted" },
  empty: { label: "empty frame", cls: "st-muted" },
  needs_review: { label: "needs review", cls: "st-warn" },
  auto: { label: "recognized", cls: "st-info" },
  confirmed: { label: "confirmed", cls: "st-good" },
  rejected: { label: "rejected", cls: "st-muted" },
};

export function StatusBadge({ status }: { status: VisitStatus }) {
  const s = STATUS[status];
  return <span className={`badge ${s.cls}`}>{t(s.label)}</span>;
}

export function visitSpecies(v: Visit): { id: number | null; sure: boolean } {
  if (v.status === "confirmed") return { id: v.confirmed_species_id, sure: true };
  return { id: v.suggested_species_id, sure: false };
}

export function VisitTitle({ v }: { v: Visit }) {
  const { name } = useSpecies();
  const sp = visitSpecies(v);
  if (sp.id == null) return <span className="muted">{v.status === "empty" ? t("no bird") : t("unknown species")}</span>;
  return (
    <span>
      {name(sp.id)}
      {!sp.sure && v.suggested_confidence != null && <span className="muted"> · {pct(v.suggested_confidence)}</span>}
    </span>
  );
}

/** Photo with detection boxes (normalized coordinates). */
export function PhotoView({ photo, showBoxes = true }: { photo: Photo; showBoxes?: boolean }) {
  return (
    <div className="photo-view">
      <img src={photo.url} alt="" />
      {showBoxes &&
        photo.boxes?.map(([x0, y0, x1, y1, s], i) => (
          <div
            key={i}
            className="box"
            style={{ left: `${x0 * 100}%`, top: `${y0 * 100}%`, width: `${(x1 - x0) * 100}%`, height: `${(y1 - y0) * 100}%` }}
          >
            <span>{t("bird {p}", { p: pct(s) })}</span>
          </div>
        ))}
    </div>
  );
}

export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setError(null);
    fn()
      .then((d) => alive && setData(d))
      .catch((e: Error) => alive && setError(e.message));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, error, reload: () => setTick((x) => x + 1) };
}

export function ErrorBox({ error }: { error: string | null }) {
  return error ? <div className="error">{t("Error: {e}", { e: error })}</div> : null;
}
