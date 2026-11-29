import { useState } from "react";
import { api } from "../api";
import { ColumnChart, HBarChart } from "../components/BarChart";
import { ErrorBox, useLoad } from "../components/common";
import { useSpecies } from "../species";
import { t } from "../i18n";

export default function StatsView() {
  const { name } = useSpecies();
  const [days, setDays] = useState(30);
  const [table, setTable] = useState(false);
  const st = useLoad(() => api.stats(days), [days]);
  const s = st.data;
  const label = (k: string) => (k === "unknown" ? t("unidentified") : name(Number(k)));
  const busiest = s ? s.hourly.indexOf(Math.max(...s.hourly)) : 0;
  const nSpecies = s ? s.totals.filter((t) => t.species !== "unknown").length : 0;

  return (
    <div>
      <div className="filters">
        <div className="seg">
          {[7, 30, 90, 365].map((d) => (
            <button key={d} className={days === d ? "on" : ""} onClick={() => setDays(d)}>
              {t("{n} days", { n: d })}
            </button>
          ))}
        </div>
        <label className="chk">
          <input type="checkbox" checked={table} onChange={(e) => setTable(e.target.checked)} /> {t("table")}
        </label>
      </div>
      <ErrorBox error={st.error} />
      {s && (
        <>
          <div className="tiles">
            <div className="stat">
              <span className="big">{s.visits}</span>
              <span>{t("bird visits")}</span>
            </div>
            <div className="stat">
              <span className="big">{nSpecies}</span>
              <span>{t("species")}</span>
            </div>
            <div className="stat">
              <span className="big">{s.visits ? `${busiest}:00` : "–"}</span>
              <span>{t("busiest hour")}</span>
            </div>
          </div>
          {s.visits === 0 ? (
            <p className="empty">{t("No visits in this period.")}</p>
          ) : table ? (
            <table className="data">
              <thead>
                <tr>
                  <th>{t("Species")}</th>
                  <th className="num">{t("Visits")}</th>
                </tr>
              </thead>
              <tbody>
                {s.totals.map((t) => (
                  <tr key={t.species}>
                    <td>{label(t.species)}</td>
                    <td className="num">{t.visits}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="charts">
              <section className="panel">
                <h3>{t("Visits by species")}</h3>
                <HBarChart bars={s.totals.map((t) => ({ key: t.species, label: label(t.species), value: t.visits }))} />
              </section>
              <section className="panel">
                <h3>{t("Visits by hour of day")}</h3>
                <ColumnChart
                  bars={s.hourly.map((v, h) => ({
                    key: String(h),
                    label: h % 3 === 0 ? String(h) : "",
                    tip: `${h}:00–${h}:59`,
                    value: v,
                  }))}
                />
              </section>
            </div>
          )}
        </>
      )}
    </div>
  );
}
