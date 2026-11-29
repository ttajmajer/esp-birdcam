import { useState } from "react";
import { api, fmtDay, fmtTime, type Photo } from "../api";
import DayPicker from "../components/DayPicker";
import { ErrorBox, useLoad } from "../components/common";
import { SpeciesSelect, useSpecies } from "../species";
import { t } from "../i18n";

export default function Gallery({ onOpen }: { onOpen: (visitId: number) => void }) {
  const { name } = useSpecies();
  const [day, setDay] = useState("");
  const [species, setSpecies] = useState<number | null>(null);
  const [showEmpty, setShowEmpty] = useState(false);
  const days = useLoad(() => api.days(), []);
  const photos = useLoad(
    () => api.photos({ day: day || undefined, species_id: species ?? undefined, hide_empty: !showEmpty, limit: 400 }),
    [day, species, showEmpty],
  );

  const groups = new Map<string, Photo[]>();
  for (const p of photos.data ?? []) {
    const k = p.taken_at.slice(0, 10);
    groups.set(k, [...(groups.get(k) ?? []), p]);
  }

  return (
    <div>
      <div className="filters">
        <DayPicker days={days.data ?? []} value={day} onChange={setDay} />
        <SpeciesSelect value={species} onChange={setSpecies} placeholder={t("any species")} allowEmpty />
        <label className="chk">
          <input type="checkbox" checked={showEmpty} onChange={(e) => setShowEmpty(e.target.checked)} /> {t("show empty frames")}
        </label>
      </div>
      <ErrorBox error={photos.error} />
      {photos.data && photos.data.length === 0 && <p className="empty">{t("No photos match these filters.")}</p>}
      {[...groups.entries()].map(([d, ps]) => (
        <section key={d}>
          <h2 className="day">
            {fmtDay(d)} <span className="muted">({ps.length})</span>
          </h2>
          <div className="grid">
            {ps.map((p) => (
              <button key={p.id} className={`tile ${p.has_bird === false ? "dim" : ""}`} onClick={() => onOpen(p.visit_id)}>
                <img src={p.thumb_url ?? p.url} alt="" loading="lazy" />
                <span className="tile-cap">
                  {fmtTime(p.taken_at)}
                  {p.species_id != null && <> · {name(p.species_id)}</>}
                </span>
              </button>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
