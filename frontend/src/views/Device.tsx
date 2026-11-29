import { useEffect, useState } from "react";
import { api, type Device } from "../api";
import { ErrorBox, useLoad } from "../components/common";
import { t } from "../i18n";

type Field = {
  key: string;
  label: string;
  min?: number;
  max?: number;
  step?: number;
  kind?: "bool" | "framesize";
  maxFs?: number;
  hint?: string;
};
const GROUPS: { title: string; fields: Field[] }[] = [
  {
    title: "Motion detection",
    fields: [
      { key: "pixel_delta", label: "Pixel threshold", min: 3, max: 120, step: 1, hint: "lower = more sensitive" },
      { key: "block_ratio", label: "Pixel share per block", min: 0.05, max: 1, step: 0.05 },
      { key: "min_blocks", label: "Min. moving blocks", min: 1, max: 100, step: 1 },
      { key: "max_block_frac", label: "Global change above", min: 0.1, max: 1, step: 0.05, hint: "fraction of the region; more = ignored (light)" },
      { key: "confirm_frames", label: "Confirmation frames", min: 1, max: 10, step: 1 },
      { key: "bg_alpha", label: "Background learning rate", min: 0.001, max: 0.5, step: 0.005 },
      { key: "night_brightness", label: "Night threshold (brightness)", min: 0, max: 255, step: 1 },
    ],
  },
  {
    title: "Photo burst",
    fields: [
      { key: "burst_count", label: "Photos per burst", min: 1, max: 10, step: 1 },
      { key: "burst_interval_ms", label: "Interval [ms]", min: 100, max: 5000, step: 50 },
      { key: "cooldown_ms", label: "Pause after burst [ms]", min: 0, max: 60000, step: 500 },
      { key: "max_photos_per_min", label: "Photo limit / min", min: 1, max: 120, step: 1 },
      { key: "pre_roll", label: "Include pre-trigger frame", kind: "bool" },
      { key: "upload_enabled", label: "Upload enabled", kind: "bool" },
    ],
  },
  {
    title: "Camera",
    fields: [
      { key: "detect_framesize", label: "Detection resolution", kind: "framesize", maxFs: 10, hint: "lower = more fps" },
      { key: "photo_framesize", label: "Photo resolution", kind: "framesize", maxFs: 13 },
      { key: "switch_skip_frames", label: "Frames after switching", min: 0, max: 10, step: 1, hint: "dropped, exposure" },
      { key: "jpeg_quality", label: "JPEG quality", min: 4, max: 40, step: 1, hint: "lower = better, larger file" },
      { key: "hmirror", label: "Horizontal mirror", kind: "bool" },
      { key: "vflip", label: "Vertical flip", kind: "bool" },
    ],
  },
];
const FRAMESIZES: [number, string][] = [
  [5, "QVGA 320×240"],
  [8, "VGA 640×480"],
  [9, "SVGA 800×600"],
  [10, "XGA 1024×768"],
  [11, "HD 1280×720"],
  [12, "SXGA 1280×1024"],
  [13, "UXGA 1600×1200"],
];

function CameraPanel({ dev }: { dev: Device }) {
  const [status, setStatus] = useState<Record<string, any> | null>(null);
  const [cfg, setCfg] = useState<Record<string, any> | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [stream, setStream] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    let alive = true;
    const poll = () =>
      api
        .cameraStatus(dev.id)
        .then((s) => alive && (setStatus(s), setErr(null)))
        .catch((e: Error) => alive && setErr(e.message));
    poll();
    api.cameraConfig(dev.id).then(setCfg).catch(() => {});
    const t = setInterval(poll, 3000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [dev.id]);

  const save = async () => {
    if (!cfg) return;
    try {
      setCfg(await api.setCameraConfig(dev.id, cfg));
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  const m = status?.motion;
  const up = status?.upload;
  return (
    <div className="camera">
      <ErrorBox error={err} />
      <div className="cam-grid">
        <section className="panel">
          <h3>{t("Preview")}</h3>
          {stream ? (
            <>
              <img className="stream" src={stream} alt={t("live preview")} />
              <button onClick={() => setStream(null)}>{t("Stop preview")}</button>
            </>
          ) : (
            <button onClick={() => api.cameraStream(dev.id).then((s) => setStream(s.url)).catch((e) => setErr(e.message))}>
              {t("Show live preview")}
            </button>
          )}
          <p className="muted">{t("Use the preview to set framing and focus. The stream comes straight from the camera.")}</p>
        </section>
        <section className="panel">
          <h3>{t("Status")}</h3>
          {status ? (
            <dl className="kv">
              <dt>Sensor</dt>
              <dd>{status.sensor}</dd>
              <dt>{t("Uptime")}</dt>
              <dd>{Math.round(status.uptime_s / 60)} min</dd>
              <dt>Wi-Fi</dt>
              <dd>{status.rssi} dBm</dd>
              <dt>{t("Frames / s")}</dt>
              <dd>
                {t("{fps} (analysis {ms} ms)", { fps: Number(status.fps).toFixed(1), ms: status.analyze_ms })}
              </dd>
              <dt>{t("Motion")}</dt>
              <dd>
                {t("{n}/{total} blocks", { n: m.changed_blocks, total: m.roi_blocks })}
                {m.global_change && t(" · global change")}
                {m.warming_up && t(" · learning background")}
              </dd>
              <dt>{t("Brightness")}</dt>
              <dd>
                {m.brightness}
                {status.night && t(" · night mode")}
              </dd>
              <dt>{t("Triggers")}</dt>
              <dd>
                {t("{n} ({photos} photos)", { n: status.triggers, photos: status.photos })}
              </dd>
              <dt>{t("Resolution switch")}</dt>
              <dd>
                {status.triggers ? t("{up} ms up, {down} ms down", { up: status.switch_up_ms, down: status.switch_down_ms }) : "–"}
              </dd>
              <dt>{t("Upload")}</dt>
              <dd>
                {t("OK {sent}, failed {failed}, dropped {dropped}, queued {queued}", up)}
              </dd>
              <dt>{t("Memory")}</dt>
              <dd>
                heap {Math.round(status.free_heap / 1024)} KB, PSRAM {Math.round(status.free_psram / 1024)} KB
              </dd>
            </dl>
          ) : (
            <p className="muted">{t("Connecting to the camera…")}</p>
          )}
        </section>
      </div>
      {cfg && (
        <section className="panel">
          <h3>{t("Settings")}</h3>
          <div className="cfg">
            {GROUPS.map((g) => (
              <fieldset key={g.title}>
                <legend>{t(g.title)}</legend>
                {g.fields.map((f) => (
                  <label key={f.key} className="cfg-row">
                    <span>
                      {t(f.label)}
                      {f.hint && <small> ({t(f.hint)})</small>}
                    </span>
                    {f.kind === "bool" ? (
                      <input type="checkbox" checked={!!cfg[f.key]} onChange={(e) => setCfg({ ...cfg, [f.key]: e.target.checked })} />
                    ) : f.kind === "framesize" ? (
                      <select value={cfg[f.key]} onChange={(e) => setCfg({ ...cfg, [f.key]: Number(e.target.value) })}>
                        {FRAMESIZES.filter(([v]) => v <= (f.maxFs ?? 13)).map(([v, l]) => (
                          <option key={v} value={v}>
                            {l}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <span className="slider">
                        <input
                          type="range"
                          min={f.min}
                          max={f.max}
                          step={f.step}
                          value={cfg[f.key]}
                          onChange={(e) => setCfg({ ...cfg, [f.key]: Number(e.target.value) })}
                        />
                        <output>{cfg[f.key]}</output>
                      </span>
                    )}
                  </label>
                ))}
              </fieldset>
            ))}
            <fieldset>
              <legend>{t("Analysis region (fractions of the frame: x0, y0, x1, y1)")}</legend>
              <input
                value={(cfg.roi ?? [0, 0, 1, 1]).join(", ")}
                onChange={(e) => setCfg({ ...cfg, roi: e.target.value.split(",").map((x) => Number(x.trim())) })}
              />
              <small className="muted">{t("e.g. 0.2, 0.3, 0.8, 1 = only the center and bottom of the frame (the feeder)")}</small>
            </fieldset>
          </div>
          <button className="primary" onClick={save}>
            {t("Save to camera")}
          </button>{" "}
          {saved && <span className="muted">{t("saved")}</span>}
        </section>
      )}
    </div>
  );
}

export default function DeviceView() {
  const devices = useLoad(() => api.devices(), []);
  const sys = useLoad(() => api.system(), []);
  const [sel, setSel] = useState<number | null>(null);
  const list = devices.data ?? [];
  const dev = list.find((d) => d.id === sel) ?? list[0];

  return (
    <div>
      <ErrorBox error={devices.error} />
      {sys.data && (
        <p className="muted">
          {t("Recognition: detector {det}, classifier {cls}. Analysis queue: {q}.", {
            det: sys.data.ml.detector ?? t("disabled"),
            cls: sys.data.ml.classifier ?? t("disabled"),
            q: sys.data.queue,
          })}
        </p>
      )}
      {devices.data && list.length === 0 && (
        <div className="panel">
          <h3>{t("No cameras")}</h3>
          <ol>
            <li>
              {t("Create a device and a token:")} <code>cd backend && uv run python -m app.cli add-device feeder</code>
            </li>
            <li>
              {t("Put the Wi-Fi credentials, server address and token into firmware/include/secrets.h and flash the firmware.")}
            </li>
            <li>{t("The camera shows up here after it uploads its first photo.")}</li>
          </ol>
        </div>
      )}
      {list.length > 1 && (
        <div className="filters">
          <select value={dev?.id} onChange={(e) => setSel(Number(e.target.value))}>
            {list.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </div>
      )}
      {dev && (
        <>
          <h2>
            {dev.name}{" "}
            <span className="muted">
              {dev.last_ip ?? t("address unknown")} · {t("last seen {when}", { when: dev.last_seen?.replace("T", " ") ?? t("never") })}
            </span>
          </h2>
          {dev.last_ip ? <CameraPanel dev={dev} /> : <p>{t("The camera has not uploaded a photo yet, so its address is unknown.")}</p>}
        </>
      )}
    </div>
  );
}
