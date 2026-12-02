export type Species = { id: number; latin: string; names: Record<string, string> };
export type Prediction = { latin: string; species_id: number | null; score: number };
export type Photo = {
  id: number;
  visit_id: number;
  taken_at: string;
  url: string;
  thumb_url: string | null;
  width: number | null;
  height: number | null;
  motion_score: number | null;
  processed: boolean;
  has_bird: boolean | null;
  bird_score: number | null;
  bird_count: number;
  boxes: number[][] | null;
  predictions: Prediction[] | null;
  species_id: number | null;
  species_score: number | null;
};
export type VisitStatus = "processing" | "empty" | "needs_review" | "auto" | "confirmed" | "rejected";
export type Visit = {
  id: number;
  device_id: number;
  started_at: string;
  ended_at: string;
  photo_count: number;
  bird_photo_count: number;
  max_birds: number;
  suggested_species_id: number | null;
  suggested_confidence: number | null;
  confirmed_species_id: number | null;
  status: VisitStatus;
  note: string | null;
  cover: Photo | null;
};
export type VisitDetail = Visit & { photos: Photo[] };
export type Observation = {
  id: number;
  day: string;
  species_id: number;
  count: number;
  note: string | null;
  status: "draft" | "approved";
  created_at: string;
  updated_at: string;
  visit_ids: number[];
  cover: Photo | null;
};
export type Day = { day: string; visits: number; photos: number };
export type Device = { id: number; name: string; last_seen: string | null; last_ip: string | null };
export type Stats = {
  days: number;
  visits: number;
  daily: { day: string; counts: Record<string, number> }[];
  hourly: number[];
  totals: { species: string; visits: number }[];
};

async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    let msg = `${r.status}`;
    try {
      const j = await r.json();
      msg = j.detail ?? msg;
    } catch {
      /* no body */
    }
    throw new Error(String(msg));
  }
  return r.status === 204 ? (undefined as T) : r.json();
}

const qs = (p: Record<string, string | number | boolean | null | undefined>) => {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(p)) if (v !== undefined && v !== null && v !== "") s.set(k, String(v));
  const out = s.toString();
  return out ? `?${out}` : "";
};

export const api = {
  species: () => req<Species[]>("GET", "/api/species"),
  days: (hide_empty = true) => req<Day[]>("GET", `/api/days${qs({ hide_empty })}`),
  photos: (p: { day?: string; species_id?: number; hide_empty?: boolean; limit?: number }) =>
    req<Photo[]>("GET", `/api/photos${qs(p)}`),
  visits: (p: { day?: string; status?: string; species_id?: number; hide_empty?: boolean; limit?: number }) =>
    req<Visit[]>("GET", `/api/visits${qs(p)}`),
  visit: (id: number) => req<VisitDetail>("GET", `/api/visits/${id}`),
  patchVisit: (id: number, body: { status?: VisitStatus; confirmed_species_id?: number; note?: string }) =>
    req<Visit>("PATCH", `/api/visits/${id}`, body),
  bulkVisits: (ids: number[], status: "rejected" | "confirmed" | "needs_review") =>
    req<{ updated: number; skipped: number }>("POST", "/api/visits/bulk", { ids, status }),
  deleteVisit: (id: number) => req<void>("DELETE", `/api/visits/${id}`),
  purgeVisits: (p: { status: string; day?: string }) =>
    req<{ visits: number; photos: number }>("POST", `/api/visits/purge${qs(p)}`),
  observations: (p: { date_from?: string; date_to?: string; species_id?: number } = {}) =>
    req<Observation[]>("GET", `/api/observations${qs(p)}`),
  createObservation: (body: { day: string; species_id: number; count: number; note?: string; visit_ids?: number[] }) =>
    req<Observation>("POST", "/api/observations", body),
  patchObservation: (id: number, body: Partial<Pick<Observation, "species_id" | "count" | "note" | "status">>) =>
    req<Observation>("PATCH", `/api/observations/${id}`, body),
  deleteObservation: (id: number) => req<void>("DELETE", `/api/observations/${id}`),
  draftObservations: (day: string) => req<Observation[]>("POST", `/api/observations/draft${qs({ day })}`),
  stats: (days = 30) => req<Stats>("GET", `/api/stats${qs({ days })}`),
  devices: () => req<Device[]>("GET", "/api/devices"),
  system: () => req<{ ml: { detector: string | null; classifier: string | null }; queue: number }>("GET", "/api/system"),
  cameraStatus: (id: number) => req<Record<string, unknown>>("GET", `/api/devices/${id}/camera/status`),
  cameraConfig: (id: number) => req<Record<string, unknown>>("GET", `/api/devices/${id}/camera/config`),
  setCameraConfig: (id: number, body: Record<string, unknown>) =>
    req<Record<string, unknown>>("POST", `/api/devices/${id}/camera/config`, body),
  cameraStream: (id: number) => req<{ url: string; snapshot: string }>("GET", `/api/devices/${id}/camera/stream-url`),
};

import { locale } from "./i18n";

export const fmtTime = (iso: string) => iso.slice(11, 16);
export const fmtDay = (iso: string) =>
  new Date(iso.slice(0, 10) + "T12:00:00").toLocaleDateString(locale(), {
    weekday: "short",
    day: "numeric",
    month: "long",
  });
export const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
export const pct = (x: number | null | undefined) => (x == null ? "–" : `${Math.round(x * 100)}%`);
