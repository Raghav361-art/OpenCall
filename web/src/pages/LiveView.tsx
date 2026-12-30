import { useState, type FormEvent } from "react";
import { api, formatDuration } from "../api";
import { EmptyState, ErrorBanner, StatusPill } from "../components/Shared";
import type { ActiveNode, CallPhase, CallSnapshot } from "../types";

function activeStage(phase: CallPhase, node: ActiveNode): "listening" | "thinking" | "speaking" | null {
  if (!phase || phase === "idle" || phase === "ending") return null;
  if (node === "audio_in" || node === "transcribing" || node === "caller") return "listening";
  if (node === "thinking" || node === "tool_call") return "thinking";
  if (node === "synthesizing" || node === "audio_out" || node === "tts") return "speaking";
  return phase === "connected" ? "listening" : null;
}

export function LiveView({ call }: { call: CallSnapshot }) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);

  const stage = call.running ? activeStage(call.phase, call.active_node) : null;

  async function handleSay(e: FormEvent) {
    e.preventDefault();
    const cleaned = text.trim();
    if (!cleaned) return;
    setError("");
    setSending(true);
    try {
      await api.say(cleaned);
      setText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send message.");
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="page-wrap page-wrap-wide">
      <div className="page-header">
        <div>
          <h1>Live call</h1>
          <p>
            {call.running
              ? `Speaking with ${call.target || "contact"}. Type a line below to send it directly.`
              : "Follow the transcript and call stages here while a call is active."}
          </p>
        </div>
      </div>

      <ErrorBanner message={error || call.last_error} />

      <div className="live-grid">
        <section className="card">
          <div className="card-header">
            <h2 className="card-title">Transcript</h2>
            <span className="card-desc">{call.transcript.length} line{call.transcript.length === 1 ? "" : "s"}</span>
          </div>
          <div className="card-body">
            {call.transcript.length === 0 ? (
              <EmptyState
                title={call.running ? "Waiting for speech" : "No active call"}
                body={
                  call.running
                    ? "Caller and assistant lines appear here as soon as they are transcribed or spoken."
                    : "Start a call from New call to see the live two-way transcript."
                }
              />
            ) : (
              <div className="transcript-box" role="log" aria-live="polite">
                {call.transcript.map((entry, idx) => (
                  <div
                    key={`${entry.time}-${idx}`}
                    className={`transcript-entry ${entry.role === "ai" ? "transcript-entry-ai" : ""}`}
                  >
                    <div className="transcript-meta">
                      <span>
                        {entry.role === "ai"
                          ? "Assistant"
                          : entry.role === "caller"
                            ? "Caller"
                            : entry.role === "tool"
                              ? "Tool"
                              : "System"}
                      </span>
                      <span className="mono">{entry.time}</span>
                    </div>
                    <div style={{ fontSize: 13.5 }}>{entry.text}</div>
                  </div>
                ))}
              </div>
            )}

            <form className="say-form" onSubmit={handleSay}>
              <label htmlFor="say-input" className="sr-only">
                Type something for the assistant to say
              </label>
              <input
                id="say-input"
                placeholder={call.running ? "Type a line to say on the call…" : "Start a call to type a line"}
                value={text}
                onChange={(e) => setText(e.target.value)}
                disabled={!call.running || sending}
              />
              <button type="submit" className="btn btn-secondary" disabled={!call.running || !text.trim() || sending}>
                Say it
              </button>
            </form>
          </div>
        </section>

        <aside className="card" aria-label="Call status panel">
          <div className="card-header">
            <h2 className="card-title">Call panel</h2>
            <StatusPill phase={call.phase} />
          </div>
          <div className="card-body">
            <div>
              <div className="card-desc">Duration</div>
              <div className="timer-readout" role="timer" aria-live="off">
                {formatDuration(call.elapsed_seconds)}
              </div>
            </div>

            {call.target && (
              <div>
                <div className="card-desc">Contact</div>
                <div style={{ fontSize: 13.5, fontWeight: 500, marginTop: 2 }}>{call.target}</div>
              </div>
            )}

            <div>
              <div className="card-desc" style={{ marginBottom: 8 }}>Stage</div>
              <div className="stage-list">
                {(["listening", "thinking", "speaking"] as const).map((item) => (
                  <div
                    key={item}
                    className={`stage-row ${stage === item ? "stage-row-active" : ""}`}
                  >
                    <span className="stage-dot" aria-hidden="true" />
                    <span style={{ textTransform: "capitalize" }}>{item}</span>
                  </div>
                ))}
              </div>
            </div>

            <button
              type="button"
              className="btn btn-danger"
              style={{ width: "100%" }}
              disabled={!call.running}
              onClick={() => void api.hangup()}
            >
              Hang up
            </button>
          </div>
        </aside>
      </div>
    </div>
  );
}
