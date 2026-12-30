import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBanner } from "../components/Shared";
import type { ModelDownloadStatus, SettingsResponse, SetupResponse, TelegramStatus } from "../types";

function formatBytes(bytes: number): string {
  if (bytes <= 0) return "0 MB";
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function SetupView({
  onRefreshParent,
  onDone,
}: {
  onRefreshParent: () => void;
  onDone: () => void;
}) {
  const [setup, setSetup] = useState<SetupResponse | null>(null);
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [tgStatus, setTgStatus] = useState<TelegramStatus | null>(null);
  const [models, setModels] = useState<ModelDownloadStatus | null>(null);

  const [groqInput, setGroqInput] = useState("");
  const [apiIdInput, setApiIdInput] = useState("");
  const [apiHashInput, setApiHashInput] = useState("");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");

  const [groqMsg, setGroqMsg] = useState("");
  const [tgMsg, setTgMsg] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [s, cfg, tg, m] = await Promise.all([
        api.getSetup(),
        api.getSettings(),
        api.getTelegramStatus(),
        api.getModelsStatus(),
      ]);
      setSetup(s);
      setSettings(cfg);
      setTgStatus(tg);
      setModels(m);
      onRefreshParent();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load setup status.");
    }
  }, [onRefreshParent]);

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

  async function saveGroq() {
    setError("");
    setGroqMsg("");
    setBusy("groq-save");
    try {
      const next = await api.updateSettings({ groq_api_key: groqInput });
      setSettings(next);
      setGroqInput("");
      setNotice("Groq API key saved. Applies from your next call.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save Groq API key.");
    } finally {
      setBusy("");
    }
  }

  async function handleTestGroq() {
    setError("");
    setGroqMsg("");
    setBusy("groq-test");
    try {
      const res = await api.testGroq(groqInput.trim() || undefined);
      setGroqMsg(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Groq test failed.");
    } finally {
      setBusy("");
    }
  }

  async function saveTelegramCreds() {
    setError("");
    setBusy("tg-creds");
    try {
      const payload: Record<string, string> = {};
      if (apiIdInput.trim()) payload.tg_api_id = apiIdInput.trim();
      if (apiHashInput.trim()) payload.tg_api_hash = apiHashInput.trim();
      const next = await api.updateSettings(payload);
      setSettings(next);
      setApiIdInput("");
      setApiHashInput("");
      setNotice("Telegram API credentials saved.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save Telegram credentials.");
    } finally {
      setBusy("");
    }
  }

  async function handleSendCode() {
    setError("");
    setTgMsg("");
    setBusy("tg-code");
    try {
      const res = await api.telegramSendCode(phone);
      setTgMsg(res.message || "Code sent.");
      setTgStatus(await api.getTelegramStatus());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send code.");
    } finally {
      setBusy("");
    }
  }

  async function handleVerify() {
    setError("");
    setTgMsg("");
    setBusy("tg-verify");
    try {
      const res = await api.telegramVerify(code, password);
      setCode("");
      setPassword("");
      setTgMsg(res.message || "Updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not verify login.");
    } finally {
      setBusy("");
    }
  }

  async function handleDownloadModels() {
    setError("");
    setBusy("models");
    try {
      const next = await api.downloadModels();
      setModels(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start model download.");
    } finally {
      setBusy("");
    }
  }

  const ffmpeg = setup?.checks.find((c) => c.id === "ffmpeg");
  const allModelsReady = models?.files.every((f) => f.present) ?? false;

  return (
    <div className="page-wrap">
      <div className="page-header">
        <div>
          <h1>Setup wizard</h1>
          <p>Configure everything right here in your browser. Changes apply from the next call without restarting.</p>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => void loadAll()}>
          Re-check
        </button>
      </div>

      <ErrorBanner message={error} />
      {notice && <div className="alert alert-success">{notice}</div>}

      {setup?.ready && (
        <div className="alert alert-success" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <span>Everything is configured. You are ready to place a call.</span>
          <button type="button" className="btn btn-primary btn-sm" onClick={onDone}>
            Go to New call
          </button>
        </div>
      )}

      {/* Step 1: Groq API Key */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">1. Groq API key</h2>
            <p className="card-desc">
              Used for Whisper speech-to-text and GPT-OSS responses.{" "}
              <a href="https://console.groq.com/keys" target="_blank" rel="noreferrer" className="btn-link">
                Get a key at console.groq.com
              </a>
            </p>
          </div>
          <span className={settings?.secrets.groq_api_key.saved ? "badge badge-green" : "badge badge-amber"}>
            {settings?.secrets.groq_api_key.saved
              ? `Saved ···${settings.secrets.groq_api_key.last4}`
              : "Missing"}
          </span>
        </div>
        <div className="card-body">
          {settings?.secrets.groq_api_key.read_only ? (
            <div className="field-hint">
              Set by environment variable <span className="mono">{settings.secrets.groq_api_key.env_name}</span> (read-only).
            </div>
          ) : (
            <div className="field">
              <label htmlFor="wizard-groq">API key (write-only)</label>
              <input
                id="wizard-groq"
                type="password"
                placeholder={settings?.secrets.groq_api_key.saved ? "Enter a new key to replace" : "gsk_..."}
                value={groqInput}
                onChange={(e) => setGroqInput(e.target.value)}
                autoComplete="off"
              />
            </div>
          )}
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {!settings?.secrets.groq_api_key.read_only && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={!groqInput.trim() || busy === "groq-save"}
                onClick={() => void saveGroq()}
              >
                Save key
              </button>
            )}
            <button
              type="button"
              className="btn btn-sm"
              disabled={busy === "groq-test" || (!groqInput.trim() && !settings?.secrets.groq_api_key.saved)}
              onClick={() => void handleTestGroq()}
            >
              {busy === "groq-test" ? "Testing…" : "Test key"}
            </button>
          </div>
          {groqMsg && <div className="alert alert-success">{groqMsg}</div>}
        </div>
      </section>

      {/* Step 2: Telegram API credentials */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">2. Telegram API ID &amp; hash</h2>
            <p className="card-desc">
              Required to connect your personal Telegram account.{" "}
              <a href="https://my.telegram.org" target="_blank" rel="noreferrer" className="btn-link">
                Create them at my.telegram.org
              </a>
            </p>
          </div>
          <span
            className={
              settings?.secrets.tg_api_id.saved && settings?.secrets.tg_api_hash.saved
                ? "badge badge-green"
                : "badge badge-amber"
            }
          >
            {settings?.secrets.tg_api_id.saved && settings?.secrets.tg_api_hash.saved ? "Saved" : "Missing"}
          </span>
        </div>
        <div className="card-body">
          <div className="grid-2">
            <div className="field">
              <label htmlFor="wizard-api-id">API ID</label>
              <input
                id="wizard-api-id"
                type="text"
                placeholder={
                  settings?.secrets.tg_api_id.saved
                    ? `Saved (···${settings.secrets.tg_api_id.last4})`
                    : "Numeric ID"
                }
                value={apiIdInput}
                disabled={settings?.secrets.tg_api_id.read_only}
                onChange={(e) => setApiIdInput(e.target.value)}
                autoComplete="off"
              />
            </div>
            <div className="field">
              <label htmlFor="wizard-api-hash">API hash</label>
              <input
                id="wizard-api-hash"
                type="password"
                placeholder={
                  settings?.secrets.tg_api_hash.saved
                    ? `Saved (···${settings.secrets.tg_api_hash.last4})`
                    : "32-character hash"
                }
                value={apiHashInput}
                disabled={settings?.secrets.tg_api_hash.read_only}
                onChange={(e) => setApiHashInput(e.target.value)}
                autoComplete="off"
              />
            </div>
          </div>
          <div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={(!apiIdInput.trim() && !apiHashInput.trim()) || busy === "tg-creds"}
              onClick={() => void saveTelegramCreds()}
            >
              Save Telegram credentials
            </button>
          </div>
        </div>
      </section>

      {/* Step 3: Telegram user login */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">3. Telegram login</h2>
            <p className="card-desc">Sign in with your phone number. Bot accounts cannot place calls.</p>
          </div>
          <span className={tgStatus?.logged_in ? "badge badge-green" : "badge badge-amber"}>
            {tgStatus?.logged_in ? "Signed in" : "Not signed in"}
          </span>
        </div>
        <div className="card-body">
          {tgStatus?.logged_in ? (
            <div className="field-hint">
              Your Telegram session is stored locally in <span className="mono">data/opencall.session</span>. You can sign out in Settings.
            </div>
          ) : (
            <>
              <div className="field">
                <label htmlFor="wizard-phone">Phone number (with country code)</label>
                <div style={{ display: "flex", gap: 8 }}>
                  <input
                    id="wizard-phone"
                    placeholder="+15551234567"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                  />
                  <button
                    type="button"
                    className="btn btn-secondary"
                    disabled={!phone.trim() || busy === "tg-code"}
                    onClick={() => void handleSendCode()}
                  >
                    Send code
                  </button>
                </div>
              </div>
              {(tgStatus?.pending_code || tgStatus?.needs_password) && (
                <div className="field">
                  <label htmlFor={tgStatus.needs_password ? "wizard-2fa" : "wizard-code"}>
                    {tgStatus.needs_password ? "Two-step password (never stored)" : "Login code (never stored)"}
                  </label>
                  <div style={{ display: "flex", gap: 8 }}>
                    {tgStatus.needs_password ? (
                      <input
                        id="wizard-2fa"
                        type="password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        autoComplete="off"
                      />
                    ) : (
                      <input
                        id="wizard-code"
                        value={code}
                        onChange={(e) => setCode(e.target.value)}
                        autoComplete="one-time-code"
                      />
                    )}
                    <button
                      type="button"
                      className="btn btn-secondary"
                      disabled={busy === "tg-verify"}
                      onClick={() => void handleVerify()}
                    >
                      Verify
                    </button>
                  </div>
                </div>
              )}
              {tgMsg && <div className="alert alert-brand">{tgMsg}</div>}
            </>
          )}
        </div>
      </section>

      {/* Step 4: Kokoro models */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">4. Kokoro voice models</h2>
            <p className="card-desc">Local CPU speech synthesis weights downloaded from kokoro-onnx releases.</p>
          </div>
          <span className={allModelsReady ? "badge badge-green" : "badge badge-amber"}>
            {allModelsReady ? "Ready" : "Missing"}
          </span>
        </div>
        <div className="card-body">
          {models?.files.map((f) => (
            <div key={f.name} style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
              <span className="mono">{f.name}</span>
              <span style={{ color: f.present ? "var(--green-text)" : "var(--text-secondary)" }}>
                {f.present ? "Installed" : "Not downloaded"}
              </span>
            </div>
          ))}
          {models?.state === "downloading" && (
            <div>
              <div className="field-hint" style={{ marginBottom: 6 }}>
                Downloading {models.current_file} ({formatBytes(models.downloaded_bytes)}
                {models.total_bytes > 0 ? ` / ${formatBytes(models.total_bytes)}` : ""}) — {models.percent}%
              </div>
              <div style={{ height: 6, borderRadius: 999, background: "var(--surface-tertiary)", overflow: "hidden" }}>
                <div style={{ width: `${models.percent}%`, height: "100%", background: "var(--brand-solid)" }} />
              </div>
            </div>
          )}
          {models?.state === "error" && <ErrorBanner message={models.error} />}
          {!allModelsReady && (
            <div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={models?.state === "downloading" || busy === "models"}
                onClick={() => void handleDownloadModels()}
              >
                {models?.state === "downloading" ? "Downloading…" : "Download models"}
              </button>
            </div>
          )}
        </div>
      </section>

      {/* Step 5: FFmpeg */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">5. FFmpeg</h2>
            <p className="card-desc">System tool required for audio streaming (must be installed outside the browser).</p>
          </div>
          <span className={ffmpeg?.ok ? "badge badge-green" : "badge badge-red"}>
            {ffmpeg?.ok ? "Installed" : "Missing"}
          </span>
        </div>
        {!ffmpeg?.ok && ffmpeg?.install_command && (
          <div className="card-body">
            <pre className="code-block">{ffmpeg.install_command}</pre>
          </div>
        )}
      </section>
    </div>
  );
}
