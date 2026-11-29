import { useState } from "react";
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
    () => api.visits({ day: day || undefined, status: status || undefined, species_id: species ?? undefined, limit: 200 }),
    [day, status, species],
  );

  const purge = async () => {
    const n = visits.data?.length ?? 0;
    const q = day
      ? t("Delete all empty and rejected visits from {day} together with their photos? This cannot be undone.", { day: fmtDay(day) })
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
      {purgeMsg && <p className="muted">{purgeMsg}</p>}
      <ErrorBox error={visits.error} />
      {visits.data && visits.data.length === 0 && (
        <p className="empty">{t("No visits. When the camera detects motion, photo bursts will show up here.")}</p>
      )}
      {[...groups.entries()].map(([d, vs]) => (
        <section key={d}>
          <h2 className="day">{fmtDay(d)}</h2>
          <div className="cards">
            {vs.map((v) => (
              <button key={v.id} className="card" onClick={() => onOpen(v.id)}>
                {v.cover?.thumb_url ? <img src={v.cover.thumb_url} alt="" loading="lazy" /> : <div className="noimg" />}
                <div className="card-body">
                  <div className="card-title">
                    <VisitTitle v={v} />
                  </div>
                  <div className="card-meta">
                    {fmtTime(v.started_at)} · {t("{n} photos", { n: v.photo_count })} <StatusBadge status={v.status} />
                  </div>
                </div>
              </button>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
