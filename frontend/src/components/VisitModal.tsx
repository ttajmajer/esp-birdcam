import { useEffect, useState } from "react";
import { api, fmtDay, fmtTime, pct, type VisitDetail } from "../api";
import { SpeciesSelect, useSpecies } from "../species";
import { PhotoView, StatusBadge } from "./common";
import { t } from "../i18n";

export default function VisitModal({ id, onClose, onChanged }: { id: number; onClose: () => void; onChanged: () => void }) {
  const { name } = useSpecies();
  const [v, setV] = useState<VisitDetail | null>(null);
  const [idx, setIdx] = useState(0);
  const [pick, setPick] = useState<number | null>(null);
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [boxes, setBoxes] = useState(true);

  const load = () =>
    api.visit(id).then((d) => {
      setV(d);
      setPick(d.confirmed_species_id ?? d.suggested_species_id);
      setNote(d.note ?? "");
      const best = d.cover ? d.photos.findIndex((p) => p.id === d.cover!.id) : 0;
      setIdx(Math.max(best, 0));
    });

  useEffect(() => {
    load().catch((e: Error) => setErr(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (!v) return;
      if (e.key === "ArrowRight") setIdx((i) => Math.min(i + 1, v.photos.length - 1));
      if (e.key === "ArrowLeft") setIdx((i) => Math.max(i - 1, 0));
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, [v, onClose]);

  const save = async (body: Parameters<typeof api.patchVisit>[1]) => {
    try {
      await api.patchVisit(id, { ...body, note });
      await load();
      onChanged();
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  const remove = async () => {
    if (!v || !confirm(t("Delete the visit and its {n} photos? This cannot be undone.", { n: v.photo_count }))) return;
    try {
      await api.deleteVisit(id);
      onChanged();
      onClose();
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  const photo = v?.photos[idx];
  return (
    <div className="modal-bg" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <button className="close" onClick={onClose} aria-label={t("close")}>
          ×
        </button>
        {err && <div className="error">{err}</div>}
        {!v ? (
          <p>{t("Loading…")}</p>
        ) : (
          <div className="visit-detail">
            <div className="viewer">
              {photo && <PhotoView photo={photo} showBoxes={boxes} />}
              <div className="strip">
                {v.photos.map((p, i) => (
                  <img
                    key={p.id}
                    src={p.thumb_url ?? p.url}
                    className={i === idx ? "sel" : p.has_bird === false ? "dim" : ""}
                    onClick={() => setIdx(i)}
                    alt=""
                  />
                ))}
              </div>
            </div>
            <aside>
              <h2>
                {fmtDay(v.started_at)}, {fmtTime(v.started_at)}–{fmtTime(v.ended_at)}
              </h2>
              <p>
                <StatusBadge status={v.status} /> {t("{n} photos, {b} with a bird", { n: v.photo_count, b: v.bird_photo_count })}
                {v.max_birds > 1 && t(", up to {n} birds at once", { n: v.max_birds })}
              </p>

              {photo && (
                <section>
                  <h3>{t("This photo ({time})", { time: fmtTime(photo.taken_at) })}</h3>
                  {photo.has_bird === false && <p className="muted">{t("The detector sees no bird.")}</p>}
                  {photo.predictions?.length ? (
                    <ul className="preds">
                      {photo.predictions.map((p) => (
                        <li key={p.latin}>
                          <span className="bar" style={{ width: `${Math.round(p.score * 100)}%` }} />
                          <span className="lbl">
                            {p.species_id ? name(p.species_id) : p.latin} <i>{p.latin}</i>
                          </span>
                          <span className="val">{pct(p.score)}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    photo.has_bird !== false && <p className="muted">{t("No species suggestion.")}</p>
                  )}
                  <label className="chk">
                    <input type="checkbox" checked={boxes} onChange={(e) => setBoxes(e.target.checked)} /> {t("detection boxes")}
                  </label>{" "}
                  <a href={photo.url} target="_blank" rel="noreferrer">
                    {t("original")}
                  </a>
                </section>
              )}

              <section>
                <h3>{t("Visit species")}</h3>
                <SpeciesSelect value={pick} onChange={setPick} />
                <textarea placeholder={t("note")} value={note} onChange={(e) => setNote(e.target.value)} rows={2} />
                <div className="row">
                  <button className="primary" disabled={pick == null} onClick={() => save({ confirmed_species_id: pick! })}>
                    {t("Confirm")}
                  </button>
                  <button onClick={() => save({ status: "rejected" })} title={t("not a bird, or the photos are useless")}>
                    {t("Reject")}
                  </button>
                  {(v.status === "confirmed" || v.status === "rejected") && (
                    <button onClick={() => save({ status: "needs_review" })}>{t("Undo")}</button>
                  )}
                  {(v.status === "empty" || v.status === "rejected") && (
                    <button className="danger" onClick={remove} title={t("deletes the visit and its photo files")}>
                      {t("Delete")}
                    </button>
                  )}
                </div>
              </section>
            </aside>
          </div>
        )}
      </div>
    </div>
  );
}
