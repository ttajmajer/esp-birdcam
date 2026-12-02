// Minimal i18n: English strings are the keys, other languages map them to translations.
// Species names come from the API (`names` by language code); the Latin name is the fallback.
// To add a language: add it to LANGS, add a dictionary below and add names in backend/app/species.py.
import { useEffect, useState } from "react";

export type Lang = "en" | "pl";
export const LANGS: { id: Lang; label: string }[] = [
  { id: "en", label: "EN" },
  { id: "pl", label: "PL" },
];

const KEY = "birdcam.lang";
const isLang = (x: string | null): x is Lang => x === "en" || x === "pl";
// ?lang=pl in the URL > saved choice > browser language
const detect = (): Lang => {
  const fromUrl = new URLSearchParams(location.search).get("lang");
  if (isLang(fromUrl)) return fromUrl;
  const saved = localStorage.getItem(KEY);
  if (isLang(saved)) return saved;
  return navigator.language.toLowerCase().startsWith("pl") ? "pl" : "en";
};

let current: Lang = detect();
document.documentElement.lang = current;
const listeners = new Set<() => void>();

export const lang = () => current;
export const locale = () => (current === "pl" ? "pl-PL" : "en-GB");

export function setLang(l: Lang) {
  current = l;
  localStorage.setItem(KEY, l);
  document.documentElement.lang = l;
  listeners.forEach((f) => f());
}

/** Re-renders the caller when the language changes. */
export function useLang(): Lang {
  const [, force] = useState(0);
  useEffect(() => {
    const f = () => force((x) => x + 1);
    listeners.add(f);
    return () => {
      listeners.delete(f);
    };
  }, []);
  return current;
}

/** Translate an English UI string; `{name}` placeholders are filled from `params`.
 *  A "context|text" key disambiguates words that translate differently (English shows `text`). */
export function t(s: string, params?: Record<string, string | number>): string {
  const en = s.includes("|") ? s.slice(s.indexOf("|") + 1) : s;
  let r = current === "pl" ? (PL[s] ?? en) : params?.n === 1 ? (EN_ONE[en] ?? en) : en;
  if (params) for (const [k, v] of Object.entries(params)) r = r.split(`{${k}}`).join(String(v));
  return r;
}

// English singular forms, used when params.n === 1
const EN_ONE: Record<string, string> = {
  "{n} photos": "{n} photo",
  "{n} photos, {b} with a bird": "{n} photo, {b} with a bird",
  "{n} days": "{n} day",
  "Delete the visit and its {n} photos? This cannot be undone.": "Delete the visit and its photo? This cannot be undone.",
};

const PL: Record<string, string> = {
  // app
  "Bird feeder": "Karmnik",
  "Bird feeder: gallery and journal": "Karmnik: galeria i dziennik",
  Visits: "Wizyty",
  Gallery: "Galeria",
  Journal: "Dziennik",
  Statistics: "Statystyki",
  Camera: "Kamera",
  Language: "Język",
  // common
  "analyzing…": "analiza…",
  "empty frame": "pusty kadr",
  "needs review": "do potwierdzenia",
  recognized: "rozpoznany",
  confirmed: "potwierdzony",
  rejected: "odrzucony",
  "no bird": "bez ptaka",
  "unknown species": "gatunek nieznany",
  unknown: "nieznany",
  "bird {p}": "ptak {p}",
  "Error: {e}": "Błąd: {e}",
  "all days": "wszystkie dni",
  "choose species": "wybierz gatunek",
  "any species": "każdy gatunek",
  visits: "wizyt",
  // visits
  "with birds": "z ptakami",
  "filter|needs review": "do potwierdzenia",
  "filter|recognized": "rozpoznane",
  "filter|confirmed": "potwierdzone",
  "empty and rejected": "puste i odrzucone",
  Refresh: "Odśwież",
  "Delete all": "Usuń wszystkie",
  "Delete all from this day": "Usuń wszystkie z tego dnia",
  "Delete all empty and rejected visits together with their photos? This cannot be undone.":
    "Usunąć wszystkie puste i odrzucone wizyty razem ze zdjęciami? Tego nie da się cofnąć.",
  "Delete all empty and rejected visits from {day} together with their photos? This cannot be undone.":
    "Usunąć wszystkie puste i odrzucone wizyty z dnia {day} razem ze zdjęciami? Tego nie da się cofnąć.",
  "(shown in the list: {n})": "(widocznych na liście: {n})",
  "Deleted {visits} visits and {photos} photos.": "Usunięto wizyt: {visits}, zdjęć: {photos}.",
  "No visits. When the camera detects motion, photo bursts will show up here.":
    "Brak wizyt. Gdy kamera wykryje ruch, serie zdjęć pojawią się tutaj.",
  "{n} photos": "{n} zdj.",
  "Select all": "Zaznacz wszystkie",
  "Selected: {n}": "Zaznaczono: {n}",
  "Clear selection": "Odznacz",
  select: "zaznacz",
  "select the whole day": "zaznacz cały dzień",
  "confirms the suggested species": "potwierdza sugerowany gatunek",
  "Tip: Shift-click selects a range, Esc clears the selection.":
    "Shift+klik zaznacza zakres, Esc czyści zaznaczenie.",
  "Changed {updated} visits.": "Zmieniono wizyt: {updated}.",
  "Changed {updated} visits, skipped {skipped} without a suggested species.":
    "Zmieniono wizyt: {updated}, pominięto bez sugerowanego gatunku: {skipped}.",
  // visit modal
  "Delete the visit and its {n} photos? This cannot be undone.": "Usunąć wizytę i {n} zdj.? Tego nie da się cofnąć.",
  close: "zamknij",
  "Loading…": "Wczytywanie…",
  "{n} photos, {b} with a bird": "{n} zdj., z ptakiem {b}",
  ", up to {n} birds at once": ", do {n} ptaków naraz",
  "This photo ({time})": "To zdjęcie ({time})",
  "The detector sees no bird.": "Detektor nie widzi ptaka.",
  "No species suggestion.": "Brak propozycji gatunku.",
  "detection boxes": "ramki detekcji",
  original: "oryginał",
  "Visit species": "Gatunek wizyty",
  note: "notatka",
  Confirm: "Potwierdź",
  "not a bird, or the photos are useless": "nie ptak albo zdjęcia bezużyteczne",
  Reject: "Odrzuć",
  Undo: "Cofnij",
  "deletes the visit and its photo files": "usuwa wizytę i pliki zdjęć",
  Delete: "Usuń",
  // gallery
  "show empty frames": "pokaż puste kadry",
  "No photos match these filters.": "Brak zdjęć dla tych filtrów.",
  // journal
  birds: "osobników",
  Save: "Zapisz",
  Cancel: "Anuluj",
  draft: "szkic",
  "visits:": "wizyty:",
  Approve: "Zatwierdź",
  Edit: "Edytuj",
  'Delete the entry "{name}"?': "Usunąć wpis „{name}”?",
  "Drafts for {day}: {n}": "Szkice dla {day}: {n}",
  "No recognized or confirmed visits on this day.": "Brak rozpoznanych ani potwierdzonych wizyt tego dnia.",
  "from confirmed and confidently recognized visits": "z potwierdzonych i pewnie rozpoznanych wizyt",
  "Draft from visits": "Utwórz szkice z wizyt",
  "add manually…": "dodaj ręcznie…",
  Add: "Dodaj",
  "The journal is empty. Confirm visits and draft entries, or add an observation manually.":
    "Dziennik jest pusty. Potwierdź wizyty i utwórz szkice albo dodaj obserwację ręcznie.",
  "{n} species": "{n} gat.",
  // stats
  unidentified: "nieustalony",
  "{n} days": "{n} dni",
  table: "tabela",
  "bird visits": "wizyt ptaków",
  species: "gatunków",
  "busiest hour": "najruchliwsza godzina",
  "No visits in this period.": "Brak wizyt w tym okresie.",
  Species: "Gatunek",
  "Visits by species": "Wizyty wg gatunku",
  "Visits by hour of day": "Wizyty wg godziny dnia",
  // camera
  "Motion detection": "Detekcja ruchu",
  "Pixel threshold": "Czułość piksela",
  "lower = more sensitive": "mniej = czulej",
  "Pixel share per block": "Udział pikseli w bloku",
  "Min. moving blocks": "Min. ruchomych bloków",
  "Global change above": "Zmiana globalna od",
  "fraction of the region; more = ignored (light)": "ułamek strefy; więcej = ignoruj (światło)",
  "Confirmation frames": "Klatek potwierdzenia",
  "Background learning rate": "Tempo uczenia tła",
  "Night threshold (brightness)": "Próg nocy (jasność)",
  "Photo burst": "Seria zdjęć",
  "Photos per burst": "Zdjęć w serii",
  "Interval [ms]": "Odstęp [ms]",
  "Pause after burst [ms]": "Przerwa po serii [ms]",
  "Photo limit / min": "Limit zdjęć / min",
  "Include pre-trigger frame": "Klatka sprzed wyzwolenia",
  "Upload enabled": "Wysyłanie włączone",
  "Detection resolution": "Rozdzielczość detekcji",
  "lower = more fps": "niska = więcej klatek/s",
  "Photo resolution": "Rozdzielczość zdjęć",
  "Frames after switching": "Klatki po przełączeniu",
  "dropped, exposure": "odrzucane, ekspozycja",
  "JPEG quality": "Jakość JPEG",
  "lower = better, larger file": "mniej = lepiej, większy plik",
  "Horizontal mirror": "Odbicie poziome",
  "Vertical flip": "Odbicie pionowe",
  Preview: "Podgląd",
  "live preview": "podgląd na żywo",
  "Stop preview": "Zatrzymaj podgląd",
  "Show live preview": "Pokaż podgląd na żywo",
  "Use the preview to set framing and focus. The stream comes straight from the camera.":
    "Podgląd służy do ustawienia kadru i ostrości. Strumień idzie bezpośrednio z kamery.",
  Status: "Stan",
  Uptime: "Czas pracy",
  "Frames / s": "Klatki / s",
  "{fps} (analysis {ms} ms)": "{fps} (analiza {ms} ms)",
  Motion: "Ruch",
  "{n}/{total} blocks": "{n}/{total} bloków",
  " · global change": " · zmiana globalna",
  " · learning background": " · uczenie tła",
  Brightness: "Jasność",
  " · night mode": " · tryb nocny",
  Triggers: "Wyzwolenia",
  "{n} ({photos} photos)": "{n} (zdjęć {photos})",
  "Resolution switch": "Przełączenie",
  "{up} ms up, {down} ms down": "{up} ms w górę, {down} ms w dół",
  Upload: "Wysyłka",
  "OK {sent}, failed {failed}, dropped {dropped}, queued {queued}":
    "OK {sent}, błędy {failed}, odrzucone {dropped}, w kolejce {queued}",
  Memory: "Pamięć",
  "Connecting to the camera…": "Łączenie z kamerą…",
  Settings: "Ustawienia",
  "Analysis region (fractions of the frame: x0, y0, x1, y1)": "Strefa analizy (ułamki kadru: x0, y0, x1, y1)",
  "e.g. 0.2, 0.3, 0.8, 1 = only the center and bottom of the frame (the feeder)":
    "np. 0.2, 0.3, 0.8, 1 = tylko środek i dół kadru (karmnik)",
  "Save to camera": "Zapisz w kamerze",
  saved: "zapisano",
  disabled: "wyłączony",
  "Recognition: detector {det}, classifier {cls}. Analysis queue: {q}.":
    "Rozpoznawanie: detektor {det}, klasyfikator {cls}. W kolejce analizy: {q}.",
  "No cameras": "Brak kamer",
  "Create a device and a token:": "Utwórz urządzenie i token:",
  "Put the Wi-Fi credentials, server address and token into firmware/include/secrets.h and flash the firmware.":
    "Wpisz Wi-Fi, adres serwera i token do firmware/include/secrets.h i wgraj firmware.",
  "The camera shows up here after it uploads its first photo.": "Kamera pojawi się tutaj po wysłaniu pierwszego zdjęcia.",
  "address unknown": "adres nieznany",
  "last seen {when}": "ostatnio {when}",
  never: "nigdy",
  "The camera has not uploaded a photo yet, so its address is unknown.":
    "Kamera jeszcze nie wysłała zdjęcia, więc jej adres jest nieznany.",
};
