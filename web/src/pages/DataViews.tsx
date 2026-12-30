import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, formatDuration } from "../api";
import { EmptyState, ErrorBanner, NavIcon } from "../components/Shared";
import type { CallRecord, InboxMessage, ToolsResponse } from "../types";

export function HistoryView() {
  const [calls, setCalls] = useState<CallRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await api.getHistory();
      setCalls(data.calls);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load call history.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="page-wrap">
      <div className="page-header">
        <div>
          <h1>History</h1>
          <p>Review past outgoing calls, durations, and saved transcripts.</p>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => void load()}>
          Refresh
        </button>
      </div>

      <ErrorBanner message={error} />

      {loading ? (
        <div className="alert">Loading call history…</div>
      ) : calls.length === 0 ? (
        <EmptyState
          title="No calls recorded yet"
          body="Finished calls are saved locally with their duration and transcript."
        />
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {calls.map((c) => {
            const expanded = openId === c.id;
            return (
              <section className="card" key={c.id}>
                <div className="panel-row">
                  <div className="panel-row-main">
                    <div className="panel-row-title">{c.target}</div>
                    <div className="panel-row-sub mono">
                      {new Date(c.started_at * 1000).toLocaleString()} · {formatDuration(c.duration_seconds)} · {c.status}
                    </div>
                  </div>
                  <button type="button" className="btn btn-sm" onClick={() => setOpenId(expanded ? null : c.id)}>
                    {expanded ? "Hide transcript" : `Transcript (${c.transcript.length})`}
                  </button>
                </div>
                {expanded && (
                  <div className="card-body" style={{ borderTop: "1px solid var(--border-default)" }}>
                    {c.transcript.length === 0 ? (
                      <div className="field-hint">No transcript lines were saved for this call.</div>
                    ) : (
                      c.transcript.map((e, i) => (
                        <div
                          key={`${c.id}-${i}`}
                          className={`transcript-entry ${e.role === "ai" ? "transcript-entry-ai" : ""}`}
                        >
                          <div className="transcript-meta">
                            <span style={{ textTransform: "capitalize" }}>{e.role}</span>
                            <span className="mono">{e.time}</span>
                          </div>
                          <div style={{ fontSize: 13 }}>{e.text}</div>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function InstructionsView({ onSaved }: { onSaved: (text: string) => void }) {
  const [text, setText] = useState("");
  const [defaultText, setDefaultText] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .getInstructions()
      .then((d) => {
        if (active) {
          setText(d.text);
          setDefaultText(d.default_text);
        }
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Could not load instructions.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleSave() {
    setSaving(true);
    setNotice("");
    setError("");
    try {
      const res = await api.saveInstructions(text);
      setText(res.text);
      onSaved(res.text);
      setNotice("Instructions saved. They apply to your next call.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save instructions.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="page-wrap">
      <div className="page-header">
        <div>
          <h1>Instructions</h1>
          <p>Guide the assistant's tone, role, and goals during phone conversations.</p>
        </div>
      </div>

      <ErrorBanner message={error} />
      {notice && <div className="alert alert-success">{notice}</div>}

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">System instructions</h2>
            <p className="card-desc">Spoken-English brevity and AI disclosure rules are always added automatically.</p>
          </div>
          {defaultText && (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => setText(defaultText)}
            >
              Reset default
            </button>
          )}
        </div>
        <div className="card-body">
          <div className="field">
            <label htmlFor="instructions-editor">What should the assistant do?</label>
            <textarea
              id="instructions-editor"
              rows={8}
              value={text}
              disabled={loading}
              onChange={(e) => setText(e.target.value)}
              placeholder="You are a helpful, friendly voice assistant."
            />
            <span className="field-hint">{text.length} / 2000 characters</span>
          </div>
        </div>
      </section>

      <div className="page-actions">
        <button
          type="button"
          className="btn btn-primary"
          disabled={loading || saving}
          onClick={() => void handleSave()}
        >
          {saving ? "Saving…" : "Save instructions"}
        </button>
      </div>
    </div>
  );
}

export function ToolsView() {
  const [data, setData] = useState<ToolsResponse | null>(null);
  const [error, setError] = useState("");
  const [modalError, setModalError] = useState("");
  const [dialogOpen, setDialogOpen] = useState(false);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [kind, setKind] = useState<"answer" | "collect" | "page" | "api">("answer");
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [key, setKey] = useState("");
  const [header, setHeader] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.getTools());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load tools.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!dialogOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDialogOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [dialogOpen]);

  function resetForm() {
    setName("");
    setDescription("");
    setKind("answer");
    setText("");
    setUrl("");
    setKey("");
    setHeader("");
    setModalError("");
  }

  async function handleAdd(e: FormEvent) {
    e.preventDefault();
    setModalError("");
    setSubmitting(true);
    try {
      const res = await api.addTool({ name, description, kind, text, url, key, header });
      setData(res.tools);
      resetForm();
      setDialogOpen(false);
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Could not add tool.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleToggleOrDelete(toolName: string, confirmDelete: boolean) {
    if (confirmDelete && !window.confirm(`Delete tool "${toolName}"?`)) return;
    setError("");
    try {
      const res = await api.deleteOrToggleTool(toolName);
      setData(res.tools);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update tool.");
    }
  }

  return (
    <div className="page-wrap">
      <div className="page-header">
        <div>
          <h1>Tools</h1>
          <p>Control what actions the assistant can take during a call.</p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => {
            resetForm();
            setDialogOpen(true);
          }}
        >
          Add tool
        </button>
      </div>

      <ErrorBanner message={error} />

      {!data ? (
        <div className="alert">Loading tools…</div>
      ) : (
        <>
          <section className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">Built-in tools</h2>
                <p className="card-desc">Core call actions included with OpenCall.</p>
              </div>
            </div>
            <div className="panel-list">
              {data.built_in.map((toolName) => {
                const off = data.off.includes(toolName);
                return (
                  <div className="panel-row" key={toolName}>
                    <div className="panel-row-main">
                      <div className="panel-row-title mono">{toolName}</div>
                      <div className="panel-row-sub">{off ? "Disabled for future calls" : "Enabled"}</div>
                    </div>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => void handleToggleOrDelete(toolName, false)}
                    >
                      {off ? "Enable" : "Disable"}
                    </button>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">Custom tools</h2>
                <p className="card-desc">Fixed answers, inbox capture, HTTPS pages, and HTTPS APIs you add.</p>
              </div>
            </div>
            {data.custom.length === 0 ? (
              <div className="card-body">
                <div className="field-hint">No custom tools yet. Use Add tool to create one.</div>
              </div>
            ) : (
              <div className="panel-list">
                {data.custom.map((t) => (
                  <div className="panel-row" key={t.name}>
                    <div className="panel-row-main">
                      <div className="panel-row-title mono">{t.name}</div>
                      <div className="panel-row-sub">
                        {t.description} · <span className="mono">{t.kind}</span>
                      </div>
                    </div>
                    <button
                      type="button"
                      className="btn btn-danger-outline btn-sm"
                      onClick={() => void handleToggleOrDelete(t.name, true)}
                    >
                      Delete
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">Python plugins</h2>
                <p className="card-desc">
                  Loaded automatically from <span className="mono">opencall/plugins/</span>.
                </p>
              </div>
            </div>
            {data.python.length === 0 ? (
              <div className="card-body">
                <div className="field-hint">No Python plugin functions detected.</div>
              </div>
            ) : (
              <div className="panel-list">
                {data.python.map((p) => (
                  <div className="panel-row" key={p.name}>
                    <div className="panel-row-main">
                      <div className="panel-row-title mono">{p.name}</div>
                      <div className="panel-row-sub">{p.description}</div>
                    </div>
                    <span className="badge">Read-only</span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}

      {dialogOpen && (
        <div
          className="dialog-backdrop"
          role="presentation"
          onClick={(e) => {
            if (e.target === e.currentTarget) setDialogOpen(false);
          }}
        >
          <form
            className="dialog-panel"
            role="dialog"
            aria-modal="true"
            aria-labelledby="add-tool-title"
            onSubmit={handleAdd}
          >
            <div className="dialog-header">
              <h2 id="add-tool-title">Add custom tool</h2>
              <button
                type="button"
                className="btn btn-ghost btn-icon"
                aria-label="Close dialog"
                onClick={() => setDialogOpen(false)}
              >
                <NavIcon name="close" />
              </button>
            </div>
            <div className="dialog-body">
              <div className="field">
                <label htmlFor="tool-name">Name</label>
                <input
                  id="tool-name"
                  placeholder="office_hours"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
                <span className="field-hint">Lowercase letters, numbers, and underscores only.</span>
              </div>
              <div className="field">
                <label htmlFor="tool-desc">When should the assistant use it?</label>
                <input
                  id="tool-desc"
                  placeholder="When callers ask for opening hours"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="tool-kind">Tool type</label>
                <select id="tool-kind" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
                  <option value="answer">Fixed answer</option>
                  <option value="collect">Save details to inbox</option>
                  <option value="page">Read web page (HTTPS)</option>
                  <option value="api">Call API (HTTPS)</option>
                </select>
              </div>
              {kind === "answer" && (
                <div className="field">
                  <label htmlFor="tool-text">Answer text</label>
                  <textarea id="tool-text" rows={3} value={text} onChange={(e) => setText(e.target.value)} required />
                </div>
              )}
              {(kind === "page" || kind === "api") && (
                <>
                  <div className="field">
                    <label htmlFor="tool-url">HTTPS URL (fixed host)</label>
                    <input
                      id="tool-url"
                      placeholder="https://api.example.com/search?q={query}"
                      value={url}
                      onChange={(e) => setUrl(e.target.value)}
                      required
                    />
                    <span className="field-hint">Redirects are blocked whenever an API key is supplied.</span>
                  </div>
                  <div className="field">
                    <label htmlFor="tool-key">API key (optional)</label>
                    <input id="tool-key" type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} />
                  </div>
                  <div className="field">
                    <label htmlFor="tool-header">Header name (optional)</label>
                    <input id="tool-header" placeholder="X-API-Key" value={header} onChange={(e) => setHeader(e.target.value)} />
                  </div>
                </>
              )}
              <ErrorBanner message={modalError} />
            </div>
            <div className="dialog-footer">
              <button type="button" className="btn btn-secondary" onClick={() => setDialogOpen(false)}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Saving…" : "Save tool"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

export function ScheduleView() {
  const [text, setText] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .getSchedule()
      .then((d) => {
        if (active) setText(d.text);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Could not load schedule.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleSave() {
    setSaving(true);
    setNotice("");
    setError("");
    try {
      await api.saveSchedule(text);
      setNotice("Schedule saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save schedule.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="page-wrap">
      <div className="page-header">
        <div>
          <h1>Schedule</h1>
          <p>Share when you are busy or free so the assistant can answer callers accurately.</p>
        </div>
      </div>

      <ErrorBanner message={error} />
      {notice && <div className="alert alert-success">{notice}</div>}

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Availability notes</h2>
            <p className="card-desc">Read by the built-in <span className="mono">check_schedule</span> tool.</p>
          </div>
        </div>
        <div className="card-body">
          <div className="field">
            <label htmlFor="schedule-text">Schedule</label>
            <textarea
              id="schedule-text"
              rows={9}
              value={text}
              disabled={loading}
              onChange={(e) => setText(e.target.value)}
              placeholder={"Monday: busy 9am to 12pm, free after 2pm\nTuesday: free all day"}
            />
            <span className="field-hint">{text.length} / 3000 characters</span>
          </div>
        </div>
      </section>

      <div className="page-actions">
        <button
          type="button"
          className="btn btn-primary"
          disabled={loading || saving}
          onClick={() => void handleSave()}
        >
          {saving ? "Saving…" : "Save schedule"}
        </button>
      </div>
    </div>
  );
}

export function MessagesView() {
  const [messages, setMessages] = useState<InboxMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await api.getMessages();
      setMessages(data.messages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load messages.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="page-wrap">
      <div className="page-header">
        <div>
          <h1>Messages</h1>
          <p>Notes captured from callers using <span className="mono">take_message</span> or custom save-details tools.</p>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => void load()}>
          Refresh
        </button>
      </div>

      <ErrorBanner message={error} />

      {loading ? (
        <div className="alert">Loading messages…</div>
      ) : messages.length === 0 ? (
        <EmptyState
          title="No messages yet"
          body="Messages left by callers during a conversation will appear here."
        />
      ) : (
        <section className="card">
          <div className="panel-list">
            {messages.map((m, i) => (
              <div className="panel-row" key={`${m.timestamp}-${i}`}>
                <div className="panel-row-main">
                  <div className="panel-row-sub mono" style={{ marginTop: 0, marginBottom: 4 }}>
                    {m.timestamp || "Saved note"}
                  </div>
                  <div className="panel-row-title" style={{ fontWeight: 400 }}>{m.text}</div>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

