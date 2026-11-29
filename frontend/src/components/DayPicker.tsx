import { fmtDay, type Day } from "../api";
import { t } from "../i18n";

/** List of days with visits; "" = all days. */
export default function DayPicker({ days, value, onChange }: { days: Day[]; value: string; onChange: (d: string) => void }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{t("all days")}</option>
      {days.map((d) => (
        <option key={d.day} value={d.day}>
          {fmtDay(d.day)} ({d.visits})
        </option>
      ))}
    </select>
  );
}
