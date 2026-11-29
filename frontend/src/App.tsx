import { useEffect, useState } from "react";
import Gallery from "./views/Gallery";
import Visits from "./views/Visits";
import Journal from "./views/Journal";
import DeviceView from "./views/Device";
import StatsView from "./views/Stats";
import VisitModal from "./components/VisitModal";
import { LANGS, lang, setLang, t } from "./i18n";

const TABS = [
  { id: "visits", label: "Visits" },
  { id: "gallery", label: "Gallery" },
  { id: "journal", label: "Journal" },
  { id: "stats", label: "Statistics" },
  { id: "camera", label: "Camera" },
] as const;
type Tab = (typeof TABS)[number]["id"];

const readHash = (): { tab: Tab; visit: number | null } => {
  const [tab, , id] = location.hash.replace(/^#\/?/, "").split("/");
  const t = (TABS.find((x) => x.id === tab)?.id ?? "visits") as Tab;
  return { tab: t, visit: id ? Number(id) : null };
};

export default function App() {
  const [route, setRoute] = useState(readHash);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const on = () => setRoute(readHash());
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);

  const openVisit = (id: number) => (location.hash = `#/${route.tab}/visit/${id}`);
  const closeVisit = () => (location.hash = `#/${route.tab}`);

  return (
    <>
      <header className="top">
        <div className="brand">{t("Bird feeder")}</div>
        <nav>
          {TABS.map((tab) => (
            <a key={tab.id} href={`#/${tab.id}`} className={route.tab === tab.id ? "active" : ""}>
              {t(tab.label)}
            </a>
          ))}
        </nav>
        <select className="lang" aria-label={t("Language")} value={lang()} onChange={(e) => setLang(e.target.value as never)}>
          {LANGS.map((l) => (
            <option key={l.id} value={l.id}>
              {l.label}
            </option>
          ))}
        </select>
      </header>
      <main key={refresh}>
        {route.tab === "visits" && <Visits onOpen={openVisit} />}
        {route.tab === "gallery" && <Gallery onOpen={openVisit} />}
        {route.tab === "journal" && <Journal onOpenVisit={openVisit} />}
        {route.tab === "stats" && <StatsView />}
        {route.tab === "camera" && <DeviceView />}
      </main>
      {route.visit != null && (
        <VisitModal
          id={route.visit}
          onClose={closeVisit}
          onChanged={() => setRefresh((x) => x + 1)}
        />
      )}
    </>
  );
}
