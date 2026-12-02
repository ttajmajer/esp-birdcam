import { useEffect, useState, type MouseEvent } from "react";
import { api, fmtDay, fmtTime, type Visit } from "../api";
import DayPicker from "../components/DayPicker";
import { ErrorBox, StatusBadge, useLoad, VisitTitle } from "../components/common";
import { SpeciesSelect } from "../species";
import { t } from "../i18n";

const FILTERS = [
  { id: "", label: "with birds" },
  { id: "needs_review", label: "filter|needs review" },
  { id: "auto", label: "filter|recognized" },
  { id: "confirmed", label: "filter|confirmed" },
  { id: "empty,rejected", label: "empty and rejected" },
];

export default function Visits({ onOpen }: { onOpen: (id: number) => void }) {
  const [day, setDay] = useState("");
  // the filter survives the view refresh after a visit changes (App remounts the view)
  const [status, setStatusState] = useState(() => sessionStorage.getItem("visits.status") ?? "");
  const setStatus = (s: string) => {
    sessionStorage.setItem("visits.status", s);
    setStatusState(s);
  };
  const [purgeMsg, setPurgeMsg] = useState<string | null>(null);
  const [species, setSpecies] = useState<number | null>(null);
  const days = useLoad(() => api.days(), []);
  const visits = useLoad(
    () =>
      api.visits({ day: day || undefined, status: status || undefined, species_id: species ?? undefined, limit: 200 }),
    [day, status, species],
  );

  // multi-select: checkbox on a card, ctrl/shift-click, or a plain click once something is selected
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [anchor, setAnchor] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => setSel(new Set()), [day, status, species]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setSel(new Set());
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const order = (visits.data ?? []).map((v) => v.id);
  const toggle = (id: number, range: boolean) => {
    const next = new Set(sel);
    if (range && anchor != null && order.includes(anchor)) {
      const [i, j] = [order.indexOf(anchor), order.indexOf(id)].sort((x, y) => x - y);
      for (const v of order.slice(i, j + 1)) next.add(v);
    } else if (next.has(id)) next.delete(id);
    else next.add(id);
    setAnchor(id);
    setSel(next);
  };
  const setMany = (ids: number[], on: boolean) => {
    const next = new Set(sel);
    for (const id of ids) on ? next.add(id) : next.delete(id);
    setSel(next);
  };
  const onCard = (e: MouseEvent, id: number) => {
    if (sel.size || e.shiftKey || e.ctrlKey || e.metaKey) toggle(id, e.shiftKey);
    else onOpen(id);
  };
  const bulk = async (s: "rejected" | "confirmed" | "needs_review") => {
    setBusy(true);
    try {
      const r = await api.bulkVisits([...sel], s);
      setPurgeMsg(
        r.skipped
          ? t("Changed {updated} visits, skipped {skipped} without a suggested species.", r)
          : t("Changed {updated} visits.", r),
      );
      setSel(new Set());
      visits.reload();
      days.reload();
    } catch (e) {
      setPurgeMsg((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const purge = async () => {
    const n = visits.data?.length ?? 0;
    const q = day
      ? t("Delete all empty and rejected visits from {day} together with their photos? This cannot be undone.", {
          day: fmtDay(day),
        })
      : t("Delete all empty and rejected visits together with their photos? This cannot be undone.");
    if (!confirm(q + (n ? "\n" + t("(shown in the list: {n})", { n: n >= 200 ? `${n}+` : n }) : ""))) return;
    try {
      const r = await api.purgeVisits({ status: "empty,rejected", day: day || undefined });
      setPurgeMsg(t("Deleted {visits} visits and {photos} photos.", r));
      visits.reload();
      days.reload();
    } catch (e) {
      setPurgeMsg((e as Error).message);
    }
  };

  const groups = new Map<string, Visit[]>();
  for (const v of visits.data ?? []) {
    const k = v.started_at.slice(0, 10);
    groups.set(k, [...(groups.get(k) ?? []), v]);
  }

  return (
    <div>
      <div className="filters">
        <DayPicker days={days.data ?? []} value={day} onChange={setDay} />
        <div className="seg">
          {FILTERS.map((f) => (
            <button key={f.id} className={status === f.id ? "on" : ""} onClick={() => setStatus(f.id)}>
              {t(f.label)}
            </button>
          ))}
        </div>
        <SpeciesSelect value={species} onChange={setSpecies} placeholder={t("any species")} allowEmpty />
        <button onClick={visits.reload}>{t("Refresh")}</button>
        {status === "empty,rejected" && (
          <button className="danger" onClick={purge} disabled={!visits.data?.length}>
            {day ? t("Delete all from this day") : t("Delete all")}
          </button>
        )}
      </div>
      {!!order.length && (
        <div className="selbar-slot">
          <div className={`selbar ${sel.size ? "on" : ""}`}>
            <label className="chk">
              <input
                type="checkbox"
                checked={sel.size > 0 && sel.size === order.length}
                ref={(el) => {
                  if (el) el.indeterminate = sel.size > 0 && sel.size < order.length;
                }}
                onChange={(e) => setSel(e.target.checked ? new Set(order) : new Set())}
              />{" "}
              {sel.size ? t("Selected: {n}", { n: sel.size }) : t("Select all")}
            </label>
            {sel.size > 0 ? (
              <>
                <button className="danger" disabled={busy} onClick={() => bulk("rejected")}>
                  {t("Reject")}
                </button>
                <button disabled={busy} onClick={() => bulk("confirmed")} title={t("confirms the suggested species")}>
                  {t("Confirm")}
                </button>
                <button disabled={busy} onClick={() => bulk("needs_review")}>
                  {t("Undo")}
                </button>
                <button onClick={() => setSel(new Set())}>{t("Clear selection")}</button>
              </>
            ) : (
              <span className="muted">{t("Tip: Shift-click selects a range, Esc clears the selection.")}</span>
            )}
          </div>
        </div>
      )}
      {purgeMsg && <p className="muted">{purgeMsg}</p>}
      <ErrorBox error={visits.error} />
      {visits.data && visits.data.length === 0 && (
        <p className="empty">{t("No visits. When the camera detects motion, photo bursts will show up here.")}</p>
      )}
      {[...groups.entries()].map(([d, vs]) => (
        <section key={d}>
          <h2 className="day">
            <label className="chk" title={t("select the whole day")}>
              <input
                type="checkbox"
                checked={vs.every((v) => sel.has(v.id))}
                onChange={(e) =>
                  setMany(
                    vs.map((v) => v.id),
                    e.target.checked,
                  )
                }
              />
            </label>{" "}
            {fmtDay(d)}
          </h2>
          <div className="cards">
            {vs.map((v) => (
              <div key={v.id} className={`card-wrap ${sel.has(v.id) ? "sel" : ""}`}>
                <input
                  type="checkbox"
                  className="card-chk"
                  aria-label={t("select")}
                  checked={sel.has(v.id)}
                  onChange={() => {}}
                  onClick={(e) => toggle(v.id, e.shiftKey)}
                />
                <button className="card" onClick={(e) => onCard(e, v.id)}>
                  {v.cover?.thumb_url ? (
                    <img src={v.cover.thumb_url} alt="" loading="lazy" />
                  ) : (
                    <div className="noimg" />
                  )}
                  <div className="card-body">
                    <div className="card-title">
                      <VisitTitle v={v} />
                    </div>
                    <div className="card-meta">
                      {fmtTime(v.started_at)} · {t("{n} photos", { n: v.photo_count })}{" "}
                      <StatusBadge status={v.status} />
                    </div>
                  </div>
                </button>
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
