import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api, type Species } from "./api";
import { lang, t } from "./i18n";

/** Common name in the UI language; the Latin name is the fallback. */
export const speciesName = (s: Species) => s.names[lang()] ?? s.names.en ?? s.latin;

export const UNKNOWN_LATIN = "Aves";
// "unknown" first, then alphabetically by the name shown
const bySpeciesName = (a: Species, b: Species) =>
  Number(b.latin === UNKNOWN_LATIN) - Number(a.latin === UNKNOWN_LATIN) ||
  speciesName(a).localeCompare(speciesName(b), lang());

type Ctx = { list: Species[]; byId: Map<number, Species>; name: (id: number | null | undefined) => string };
const SpeciesCtx = createContext<Ctx>({ list: [], byId: new Map(), name: () => "?" });

export function SpeciesProvider({ children }: { children: ReactNode }) {
  const [list, setList] = useState<Species[]>([]);
  useEffect(() => {
    api.species().then(setList).catch(() => setList([]));
  }, []);
  const byId = new Map(list.map((s) => [s.id, s]));
  const sp = (s: Species | undefined) => (s ? speciesName(s) : undefined);
  const name = (id: number | null | undefined) => (id == null ? t("unknown") : (sp(byId.get(id)) ?? `#${id}`));
  return <SpeciesCtx.Provider value={{ list, byId, name }}>{children}</SpeciesCtx.Provider>;
}

export const useSpecies = () => useContext(SpeciesCtx);

export function SpeciesSelect({
  value,
  onChange,
  placeholder = t("choose species"),
  allowEmpty = false,
}: {
  value: number | null;
  onChange: (id: number | null) => void;
  placeholder?: string;
  allowEmpty?: boolean;
}) {
  const { list } = useSpecies();
  return (
    <select value={value ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}>
      <option value="" disabled={!allowEmpty}>
        {placeholder}
      </option>
      {[...list].sort(bySpeciesName).map((s) => (
        <option key={s.id} value={s.id}>
          {speciesName(s)} ({s.latin})
        </option>
      ))}
    </select>
  );
}
