import { useState } from "react";
import { api } from "../api";
import { ErrorBanner } from "../components/Shared";
import type { CallSnapshot } from "../types";

interface CallViewProps {
  call: CallSnapshot;
  disclosure: string;
  instructions: string;
  setupReady: boolean;
  missingCount: number;
  onStarted: () => void;
  onOpenInstructions: () => void;
  onOpenSetup: () => void;
}

export function CallView({
  call,
  disclosure,
  instructions,
  setupReady,
  missingCount,
  onStarted,
  onOpenInstructions,
  onOpenSetup,
}: CallViewProps) {
  const [target, setTarget] = useState("");
  const [greeting, setGreeting] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const preview = greeting.trim()
    ? `${disclosure} ${greeting.trim()}`
    : `${disclosure} Can you hear me?`;

  const shortInstructions =
    instructions.length > 140 ? `${instructions.slice(0, 140).trim()}…` : instructions;

  async function handleStart() {
    setError("");
    setBusy(true);
    try {
      await api.startCall({ target: target.trim(), greeting: greeting.trim() });
      onStarted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the call.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page-wrap">
      <div className="page-header">
        <div>
          <h1>New call</h1>
          <p>Choose who to call and confirm the opening message before dialing.</p>
        </div>
      </div>

      {!setupReady && (
        <div className="alert alert-amber" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <span>
            {missingCount} setup item{missingCount === 1 ? "" : "s"} must be completed before placing a real call.
          </span>
          <button type="button" className="btn btn-sm" onClick={onOpenSetup}>
            Open Setup
          </button>
        </div>
      )}

      {call.running && (
        <div className="alert alert-brand" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <span>A call to {call.target || "a contact"} is currently active. Only one call can run at a time.</span>
          <button type="button" className="btn btn-sm" onClick={onStarted}>
            View Live call
          </button>
        </div>
      )}

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Recipient &amp; greeting</h2>
            <p className="card-desc">Every call opens by saying it is an AI assistant and that it is transcribed.</p>
          </div>
        </div>
        <div className="card-body">
          <div className="field">
            <label htmlFor="target-input">Who to call</label>
            <input
              id="target-input"
              placeholder="@username or phone number"
              value={target}
              onChange={(e) => setTarget(e.target.value)}
              disabled={call.running}
              autoComplete="off"
            />
          </div>

          <div className="field">
            <label htmlFor="greeting-input">Custom greeting (optional)</label>
            <input
              id="greeting-input"
              placeholder="Checking in about tomorrow's schedule."
              value={greeting}
              onChange={(e) => setGreeting(e.target.value)}
              disabled={call.running}
            />
          </div>

          <div className="alert" style={{ fontSize: 12.5 }}>
            <strong style={{ display: "block", fontSize: 11, color: "var(--text-secondary)", marginBottom: 3, textTransform: "uppercase", letterSpacing: "0.05em" }}>
              Opening disclosure preview
            </strong>
            {preview}
          </div>
        </div>
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Assistant instructions</h2>
            <p className="card-desc">Controls how the assistant behaves during the conversation.</p>
          </div>
          <button type="button" className="btn-link" onClick={onOpenInstructions}>
            Edit instructions
          </button>
        </div>
        <div className="card-body">
          <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)" }}>
            {shortInstructions || "Using default assistant instructions."}
          </p>
        </div>
      </section>

      <ErrorBanner message={error || call.last_error} />

      <div className="page-actions">
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy || call.running || !target.trim()}
          onClick={() => void handleStart()}
        >
          {busy ? "Starting…" : "Start call"}
        </button>
      </div>
    </div>
  );
}
