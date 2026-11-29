import { StrictMode } from "react";
import { t, useLang } from "./i18n";
import { createRoot } from "react-dom/client";
import App from "./App";
import { SpeciesProvider } from "./species";
import "./styles.css";

// remount everything on a language change, so that every label and date is re-rendered
function Root() {
  const lang = useLang();
  document.title = t("Bird feeder: gallery and journal");
  return (
    <SpeciesProvider key={lang}>
      <App />
    </SpeciesProvider>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
