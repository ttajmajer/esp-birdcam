import { useState } from "react";
import { api, fmtDay, today, type Observation } from "../api";
import { ErrorBox, useLoad } from "../components/common";
import { SpeciesSelect, useSpecies } from "../species";
import { t } from "../i18n";

function Entry({ o, onChanged, onOpenVisit }: { o: Observation; onChanged: () => void; onOpenVisit: (id: number) => void }) {
  const { name, byId } = useSpecies();
  const [edit, setEdit] = useState(false);
  const [species, setSpecies] = useState<number | null>(o.species_id);
  const [count, setCount] = useState(o.count);
  const [note, setNote] = useState(o.note ?? "");

  const save = async (extra: Partial<Observation> = {}) => {
    await api.patchObservation(o.id, { species_id: species ?? o.species_id, count, note, ...extra });
    setEdit(false);
    onChanged();
  };

  return (
    <li className={`entry ${o.status}`}>
      {o.cover?.thumb_url ? (
        <img src={o.cover.thumb_url} alt="" onClick={() => o.visit_ids[0] && onOpenVisit(o.visit_ids[0])} />
      ) : (
        <div className="noimg" />
      )}
      <div className="entry-body">
        {edit ? (
          <div className="edit">
            <SpeciesSelect value={species} onChange={setSpecies} />
            <label>
              {t("birds")} <input type="number" min={1} value={count} onChange={(e) => setCount(Number(e.target.value))} />
            </label>
            <textarea rows={2} value={note} placeholder={t("note")} onChange={(e) => setNote(e.target.value)} />
            <div className="row">
              <button className="primary" onClick={() => save()}>
                {t("Save")}
              </button>
              <button onClick={() => setEdit(false)}>{t("Cancel")}</button>
            </div>
          </div>
        ) : (
          <>
            <div className="entry-title">
              <strong>{name(o.species_id)}</strong> <i className="muted">{byId.get(o.species_id)?.latin}</i>
              {o.count > 1 && <span> × {o.count}</span>}
              {o.status === "draft" && <span className="badge st-warn">{t("draft")}</span>}
            </div>
            {o.note && <p>{o.note}</p>}
            <div className="entry-meta">
              {o.visit_ids.length > 0 && (
                <>
                  {t("visits:")}{" "}
                  {o.visit_ids.map((id) => (
                    <a key={id} href="#" onClick={(e) => (e.preventDefault(), onOpenVisit(id))}>
                      #{id}{" "}
                    </a>
                  ))}
                </>
              )}
            </div>
            <div className="row">
              {o.status === "draft" && (
                <button className="primary" onClick={() => save({ status: "approved" })}>
                  {t("Approve")}
                </button>
              )}
              <button onClick={() => setEdit(true)}>{t("Edit")}</button>
              <button
                onClick={async () => {
                  if (confirm(t('Delete the entry "{name}"?', { name: name(o.species_id) }))) {
                    await api.deleteObservation(o.id);
                    onChanged();
                  }
                }}
              >
                {t("Delete")}
              </button>
            </div>
          </>
        )}
      </div>
    </li>
  );
}

export default function Journal({ onOpenVisit }: { onOpenVisit: (id: number) => void }) {
  const [day, setDay] = useState(today());
  const [newSpecies, setNewSpecies] = useState<number | null>(null);
  const [newCount, setNewCount] = useState(1);
  const [msg, setMsg] = useState<string | null>(null);
  const obs = useLoad(() => api.observations(), []);

  const groups = new Map<string, Observation[]>();
  for (const o of obs.data ?? []) groups.set(o.day, [...(groups.get(o.day) ?? []), o]);

  const draft = async () => {
    const r = await api.draftObservations(day);
    setMsg(r.length ? t("Drafts for {day}: {n}", { day: fmtDay(day), n: r.length }) : t("No recognized or confirmed visits on this day."));
    obs.reload();
  };
  const add = async () => {
    if (newSpecies == null) return;
    await api.createObservation({ day, species_id: newSpecies, count: newCount });
    setNewSpecies(null);
    setNewCount(1);
    obs.reload();
  };

  return (
    <div>
      <div className="filters">
        <input type="date" value={day} onChange={(e) => setDay(e.target.value)} />
        <button className="primary" onClick={draft} title={t("from confirmed and confidently recognized visits")}>
          {t("Draft from visits")}
        </button>
        <span className="sep" />
        <SpeciesSelect value={newSpecies} onChange={setNewSpecies} placeholder={t("add manually…")} />
        <input type="number" min={1} value={newCount} onChange={(e) => setNewCount(Number(e.target.value))} className="num" />
        <button onClick={add} disabled={newSpecies == null}>
          {t("Add")}
        </button>
      </div>
      {msg && <div className="info">{msg}</div>}
      <ErrorBox error={obs.error} />
      {obs.data && obs.data.length === 0 && (
        <p className="empty">{t("The journal is empty. Confirm visits and draft entries, or add an observation manually.")}</p>
      )}
      {[...groups.entries()].map(([d, os]) => (
        <section key={d}>
          <h2 className="day">
            {fmtDay(d)} <span className="muted">· {t("{n} species", { n: os.length })}</span>
          </h2>
          <ul className="entries">
            {os.map((o) => (
              <Entry key={o.id} o={o} onChanged={obs.reload} onOpenVisit={onOpenVisit} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
