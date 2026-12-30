import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBanner } from "../components/Shared";
import type { ModelDownloadStatus, SettingsResponse, TelegramStatus, ThemeMode } from "../types";

const VOICES = [
  "af_heart",
  "af_alloy",
  "af_aoede",
  "af_bella",
  "af_jessica",
  "af_kore",
  "af_nicole",
  "af_nova",
  "af_river",
  "af_sarah",
  "af_sky",
  "am_adam",
  "am_echo",
  "am_eric",
  "am_fenrir",
  "am_liam",
  "am_michael",
  "am_onyx",
  "am_puck",
  "bf_alice",
  "bf_emma",
  "bf_isabella",
  "bf_lily",
  "bm_daniel",
  "bm_fable",
  "bm_george",
  "bm_lewis",
];

function formatBytes(bytes: number): string {
  if (bytes <= 0) return "0 MB";
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function SettingsView({
  theme,
  onThemeChange,
  onRefreshParent,
}: {
  theme: ThemeMode;
  onThemeChange: (mode: ThemeMode) => void;
  onRefreshParent: () => void;
}) {
  const [data, setData] = useState<SettingsResponse | null>(null);
  const [tgStatus, setTgStatus] = useState<TelegramStatus | null>(null);
  const [models, setModels] = useState<ModelDownloadStatus | null>(null);

  const [groqInput, setGroqInput] = useState("");
  const [apiIdInput, setApiIdInput] = useState("");
  const [apiHashInput, setApiHashInput] = useState("");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");

  const [voice, setVoice] = useState("af_heart");
  const [sttLang, setSttLang] = useState("");
  const [vadThreshold, setVadThreshold] = useState(400);
  const [pauseSeconds, setPauseSeconds] = useState(0.8);
  const [turnSeconds, setTurnSeconds] = useState(2.0);
  const [instructions, setInstructions] = useState("");
  const [defaultGreeting, setDefaultGreeting] = useState("");

  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  const syncFromResponse = useCallback((cfg: SettingsResponse) => {
    setData(cfg);
    setVoice(cfg.settings.voice.value);
    setSttLang(cfg.settings.stt_lang.value);
    setVadThreshold(cfg.settings.vad_threshold.value);
    setPauseSeconds(cfg.settings.pause_seconds.value);
    setTurnSeconds(cfg.settings.turn_seconds.value);
    setInstructions(cfg.settings.system_instructions.value);
    setDefaultGreeting(cfg.settings.default_greeting.value);
  }, []);

  const loadAll = useCallback(async () => {
    try {
      const [cfg, tg, m] = await Promise.all([
        api.getSettings(),
        api.getTelegramStatus(),
        api.getModelsStatus(),
      ]);
      syncFromResponse(cfg);
      setTgStatus(tg);
      setModels(m);
      onRefreshParent();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load settings.");
    }
  }, [syncFromResponse, onRefreshParent]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (models?.state !== "downloading") return;
    const id = window.setInterval(() => {
      void api.getModelsStatus().then((next) => {
        setModels(next);
        if (next.state !== "downloading") void loadAll();
      });
    }, 600);
    return () => window.clearInterval(id);
  }, [models?.state, loadAll]);

  async function saveFields(payload: Record<string, string | number>, clearFn?: () => void) {
    setError("");
    setNotice("");
    setBusy("save");
    try {
      const next = await api.updateSettings(payload);
      syncFromResponse(next);
      clearFn?.();
      setNotice("Saved. Changes apply from your next call without restarting.");
      onRefreshParent();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save settings.");
    } finally {
      setBusy("");
    }
  }

  async function handleDeleteSecret(key: "groq_api_key" | "tg_api_id" | "tg_api_hash", label: string) {
    if (!window.confirm(`Remove saved ${label}?`)) return;
    setError("");
    setNotice("");
    try {
      const next = await api.deleteSecret(key);
      syncFromResponse(next);
      setNotice(`${label} removed.`);
      onRefreshParent();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove secret.");
    }
  }

  async function handleTestGroq() {
    setError("");
    setNotice("");
    setBusy("test");
    try {
      const res = await api.testGroq(groqInput.trim() || undefined);
      setNotice(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Groq key test failed.");
    } finally {
      setBusy("");
    }
  }

  async function handleLogout() {
    if (!window.confirm("Sign out of Telegram and remove the local session file?")) return;
    setError("");
    setNotice("");
    try {
      const res = await api.telegramLogout();
      setNotice(res.message);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign out.");
    }
  }

  async function handleSendCode() {
    setError("");
    setNotice("");
    try {
      const res = await api.telegramSendCode(phone);
      setNotice(res.message || "Code sent.");
      setTgStatus(await api.getTelegramStatus());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send login code.");
    }
  }

  async function handleVerify() {
    setError("");
    setNotice("");
    try {
      const res = await api.telegramVerify(code, password);
      setCode("");
      setPassword("");
      setNotice(res.message || "Updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not verify login.");
    }
  }

  async function handleDownloadModels() {
    setError("");
    try {
      setModels(await api.downloadModels());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start model download.");
    }
  }

  return (
    <div className="page-wrap">
      <div className="page-header">
        <div>
          <h1>Settings</h1>
          <p>Changes are saved locally to <span className="mono">data/settings.json</span> and apply from your next call without restarting.</p>
        </div>
      </div>

      <ErrorBanner message={error} />
      {notice && <div className="alert alert-success">{notice}</div>}

      {/* Appearance */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Appearance</h2>
            <p className="card-desc">Choose light, dark, or match your system preference.</p>
          </div>
        </div>
        <div className="card-body">
          <div className="panel-row" style={{ padding: 0 }}>
            <div className="panel-row-main">
              <div className="panel-row-title">Theme</div>
              <div className="panel-row-sub">Stored in this browser only.</div>
            </div>
            <div className="segmented" role="group" aria-label="Theme">
              {(["light", "dark", "system"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  aria-pressed={theme === mode}
                  onClick={() => onThemeChange(mode)}
                  style={{ textTransform: "capitalize" }}
                >
                  {mode}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* API keys (write-only) */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">API keys</h2>
            <p className="card-desc">Write-only: the browser only sees whether a key is saved and its last 4 characters.</p>
          </div>
        </div>
        <div className="card-body">
          {(
            [
              {
                key: "groq_api_key" as const,
                label: "Groq API key",
                value: groqInput,
                setter: setGroqInput,
                placeholder: "gsk_...",
                type: "password",
                href: "https://console.groq.com/keys",
              },
              {
                key: "tg_api_id" as const,
                label: "Telegram API ID",
                value: apiIdInput,
                setter: setApiIdInput,
                placeholder: "Numeric ID",
                type: "text",
                href: "https://my.telegram.org",
              },
              {
                key: "tg_api_hash" as const,
                label: "Telegram API hash",
                value: apiHashInput,
                setter: setApiHashInput,
                placeholder: "32-character hash",
                type: "password",
                href: "https://my.telegram.org",
              },
            ]
          ).map((item) => {
            const info = data?.secrets[item.key];
            return (
              <div key={item.key} className="field" style={{ paddingBottom: 12, borderBottom: "1px solid var(--border-default)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <label htmlFor={`setting-${item.key}`}>
                    {item.label}{" "}
                    <a href={item.href} target="_blank" rel="noreferrer" className="btn-link" style={{ fontWeight: 400, fontSize: 12 }}>
                      Get key
                    </a>
                  </label>
                  <span className={info?.saved ? "badge badge-green" : "badge"}>
                    {info?.saved
                      ? info.read_only
                        ? `Env override ···${info.last4}`
                        : `Saved ···${info.last4}`
                      : "Not set"}
                  </span>
                </div>
                {info?.read_only ? (
                  <span className="field-hint">
                    Controlled by environment variable <span className="mono">{info.env_name}</span> (read-only).
                  </span>
                ) : (
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <input
                      id={`setting-${item.key}`}
                      type={item.type}
                      style={{ flex: 1, minWidth: 180 }}
                      placeholder={info?.saved ? "Enter new value to replace" : item.placeholder}
                      value={item.value}
                      onChange={(e) => item.setter(e.target.value)}
                      autoComplete="off"
                    />
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={!item.value.trim() || busy === "save"}
                      onClick={() => void saveFields({ [item.key]: item.value }, () => item.setter(""))}
                    >
                      Save
                    </button>
                    {item.key === "groq_api_key" && (
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={busy === "test" || (!item.value.trim() && !info?.saved)}
                        onClick={() => void handleTestGroq()}
                      >
                        Test
                      </button>
                    )}
                    {info?.saved && (
                      <button
                        type="button"
                        className="btn btn-danger-outline btn-sm"
                        onClick={() => void handleDeleteSecret(item.key, item.label)}
                      >
                        Delete
                      </button>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {/* Telegram account */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Telegram account</h2>
            <p className="card-desc">Log in with a personal phone number. Login codes and 2FA passwords are never stored.</p>
          </div>
          <span className={tgStatus?.logged_in ? "badge badge-green" : "badge"}>
            {tgStatus?.logged_in ? "Signed in" : "Signed out"}
          </span>
        </div>
        <div className="card-body">
          {tgStatus?.logged_in ? (
            <div>
              <button type="button" className="btn btn-danger-outline btn-sm" onClick={() => void handleLogout()}>
                Log out
              </button>
            </div>
          ) : (
            <>
              <div style={{ display: "flex", gap: 8 }}>
                <input
                  placeholder="+15551234567"
                  aria-label="Telegram phone number"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                />
                <button type="button" className="btn btn-secondary" disabled={!phone.trim()} onClick={() => void handleSendCode()}>
                  Send code
                </button>
              </div>
              {(tgStatus?.pending_code || tgStatus?.needs_password) && (
                <div style={{ display: "flex", gap: 8 }}>
                  {tgStatus.needs_password ? (
                    <input
                      type="password"
                      placeholder="Two-step password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      autoComplete="off"
                    />
                  ) : (
                    <input
                      placeholder="Login code"
                      value={code}
                      onChange={(e) => setCode(e.target.value)}
                      autoComplete="one-time-code"
                    />
                  )}
                  <button type="button" className="btn btn-secondary" onClick={() => void handleVerify()}>
                    Verify
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </section>

      {/* Models & voice */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Models &amp; voice</h2>
            <p className="card-desc">Local Kokoro ONNX voice files and speech recognition language.</p>
          </div>
        </div>
        <div className="card-body">
          {models?.files.map((f) => (
            <div key={f.name} style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
              <span className="mono">{f.name}</span>
              <span className={f.present ? "badge badge-green" : "badge badge-amber"}>
                {f.present ? "Installed" : "Missing"}
              </span>
            </div>
          ))}
          {models?.state === "downloading" && (
            <div className="field-hint">
              Downloading {models.current_file}: {formatBytes(models.downloaded_bytes)} ({models.percent}%)
            </div>
          )}
          {models?.files.some((f) => !f.present) && (
            <div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={models.state === "downloading"}
                onClick={() => void handleDownloadModels()}
              >
                {models.state === "downloading" ? "Downloading…" : "Download missing models"}
              </button>
            </div>
          )}
          <div className="grid-2">
            <div className="field">
              <label htmlFor="setting-voice">Voice</label>
              <select
                id="setting-voice"
                value={voice}
                disabled={data?.settings.voice.read_only}
                onChange={(e) => setVoice(e.target.value)}
              >
                {VOICES.map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="setting-lang">Speech language (ISO code, optional)</label>
              <input
                id="setting-lang"
                placeholder="en (leave blank for auto)"
                value={sttLang}
                disabled={data?.settings.stt_lang.read_only}
                onChange={(e) => setSttLang(e.target.value)}
              />
            </div>
          </div>
        </div>
      </section>

      {/* Audio & conversation tuning */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Conversation &amp; audio</h2>
            <p className="card-desc">Adjust turn timing, default greeting, and base instructions.</p>
          </div>
        </div>
        <div className="card-body">
          <div className="grid-2">
            <div className="field">
              <label htmlFor="setting-vad">Silence threshold (RMS)</label>
              <input
                id="setting-vad"
                type="number"
                min={50}
                max={5000}
                step={50}
                value={vadThreshold}
                disabled={data?.settings.vad_threshold.read_only}
                onChange={(e) => setVadThreshold(Number(e.target.value))}
              />
              <span className="field-hint">Raise if background noise triggers transcription.</span>
            </div>
            <div className="field">
              <label htmlFor="setting-turn">Reply wait time (seconds)</label>
              <input
                id="setting-turn"
                type="number"
                min={0.2}
                max={10}
                step={0.1}
                value={turnSeconds}
                disabled={data?.settings.turn_seconds.read_only}
                onChange={(e) => setTurnSeconds(Number(e.target.value))}
              />
              <span className="field-hint">Quiet window before the assistant answers.</span>
            </div>
          </div>
          <div className="field">
            <label htmlFor="setting-pause">Sentence pause (seconds)</label>
            <input
              id="setting-pause"
              type="number"
              min={0.2}
              max={5}
              step={0.1}
              value={pauseSeconds}
              disabled={data?.settings.pause_seconds.read_only}
              onChange={(e) => setPauseSeconds(Number(e.target.value))}
            />
          </div>
          <div className="field">
            <label htmlFor="setting-greeting">Default greeting</label>
            <input
              id="setting-greeting"
              value={defaultGreeting}
              disabled={data?.settings.default_greeting.read_only}
              onChange={(e) => setDefaultGreeting(e.target.value)}
            />
            <span className="field-hint">The AI + transcription disclosure is always prepended if missing.</span>
          </div>
          <div className="field">
            <label htmlFor="setting-inst">Default AI instructions</label>
            <textarea
              id="setting-inst"
              rows={3}
              value={instructions}
              disabled={data?.settings.system_instructions.read_only}
              onChange={(e) => setInstructions(e.target.value)}
            />
          </div>
        </div>
      </section>

      <div className="page-actions">
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy === "save"}
          onClick={() =>
            void saveFields({
              voice,
              stt_lang: sttLang,
              vad_threshold: vadThreshold,
              pause_seconds: pauseSeconds,
              turn_seconds: turnSeconds,
              default_greeting: defaultGreeting,
              system_instructions: instructions,
            })
          }
        >
          {busy === "save" ? "Saving…" : "Save preferences"}
        </button>
      </div>
    </div>
  );
}
