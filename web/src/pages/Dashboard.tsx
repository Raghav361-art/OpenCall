import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { BrandMark, ErrorBanner, NavIcon } from "../components/Shared";
import type { ActiveNode, AppState, CallPhase, CallSnapshot, PageId, ThemeMode } from "../types";
import { CallView } from "./CallView";
import { HistoryView, InstructionsView, MessagesView, ScheduleView, ToolsView } from "./DataViews";
import { LiveView } from "./LiveView";
import { SettingsView } from "./SettingsView";
import { SetupView } from "./SetupView";

interface NavGroup {
  label: string;
  items: { id: PageId; label: string }[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    label: "Calls",
    items: [
      { id: "new-call", label: "New call" },
      { id: "live-call", label: "Live call" },
      { id: "history", label: "History" },
    ],
  },
  {
    label: "Assistant",
    items: [
      { id: "instructions", label: "Instructions" },
      { id: "tools", label: "Tools" },
      { id: "schedule", label: "Schedule" },
    ],
  },
  {
    label: "Inbox",
    items: [{ id: "messages", label: "Messages" }],
  },
  {
    label: "System",
    items: [
      { id: "setup", label: "Setup" },
      { id: "settings", label: "Settings" },
    ],
  },
];

const EMPTY_CALL: CallSnapshot = {
  running: false,
  phase: "idle",
  active_node: "idle",
  target: "",
  elapsed_seconds: 0,
  last_error: "",
  logs: [],
  transcript: [],
};

interface DashboardProps {
  onGoHome: () => void;
  theme: ThemeMode;
  onThemeChange: (mode: ThemeMode) => void;
}

export function Dashboard({ onGoHome, theme, onThemeChange }: DashboardProps) {
  const [page, setPage] = useState<PageId>("new-call");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [state, setState] = useState<AppState | null>(null);
  const [call, setCall] = useState<CallSnapshot>(EMPTY_CALL);
  const [offline, setOffline] = useState(false);
  const [initialRouted, setInitialRouted] = useState(false);

  const refreshState = useCallback(async () => {
    try {
      const next = await api.getState();
      setState(next);
      setCall(next.call);
      setOffline(false);
      if (!initialRouted) {
        setInitialRouted(true);
        if (!next.setup_ready) {
          setPage("setup");
        }
      }
    } catch {
      setOffline(true);
    }
  }, [initialRouted]);

  useEffect(() => {
    void refreshState();
  }, [refreshState]);

  useEffect(() => {
    const source = new EventSource("/api/events");
    source.onmessage = (event) => {
      setOffline(false);
      try {
        const payload = JSON.parse(event.data) as Record<string, unknown>;
        const type = String(payload.type || "");
        if (type === "snapshot") {
          setCall(payload as unknown as CallSnapshot);
        } else if (type === "call_started") {
          setCall((prev) => ({
            ...prev,
            running: true,
            phase: "loading",
            active_node: "caller",
            target: String(payload.target || ""),
            elapsed_seconds: 0,
            last_error: "",
            transcript: [],
          }));
        } else if (type === "call_event") {
          const kind = String(payload.event || "");
          const phase = (payload.phase || "idle") as CallPhase;
          setCall((prev) => {
            const next: CallSnapshot = { ...prev, phase };
            if (
              kind === "audio_in" ||
              kind === "transcribing" ||
              kind === "thinking" ||
              kind === "tool_call" ||
              kind === "synthesizing" ||
              kind === "audio_out" ||
              kind === "caller"
            ) {
              next.active_node = kind as ActiveNode;
            }
            if (kind === "transcript") {
              next.transcript = [
                ...prev.transcript,
                {
                  time: String(payload.time || ""),
                  role: (payload.role || "system") as "ai" | "caller" | "tool" | "system",
                  text: String(payload.text || ""),
                },
              ];
            }
            if (kind === "error") {
              next.last_error = String(payload.message || "");
            }
            return next;
          });
        } else if (type === "call_ended") {
          setCall((prev) => ({
            ...prev,
            running: false,
            phase: "idle",
            active_node: "idle",
          }));
          void refreshState();
        }
      } catch {
        // Ignore malformed SSE payload
      }
    };
    source.onerror = () => setOffline(true);
    return () => source.close();
  }, [refreshState]);

  useEffect(() => {
    if (!call.running || call.phase !== "connected") return;
    const id = window.setInterval(() => {
      setCall((prev) => ({ ...prev, elapsed_seconds: prev.elapsed_seconds + 1 }));
    }, 1000);
    return () => window.clearInterval(id);
  }, [call.running, call.phase]);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  function selectPage(next: PageId) {
    setPage(next);
    setDrawerOpen(false);
  }

  return (
    <div className="app-shell">
      <div className="mobile-bar">
        <button
          type="button"
          className="btn btn-ghost btn-icon"
          aria-label="Open navigation menu"
          aria-expanded={drawerOpen}
          onClick={() => setDrawerOpen(true)}
        >
          <NavIcon name="menu" />
        </button>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 8, fontWeight: 600, fontSize: 14 }}>
          <BrandMark />
          OpenCall
        </span>
        <span style={{ width: 32 }} aria-hidden="true" />
      </div>

      {drawerOpen && (
        <div
          className="drawer-backdrop"
          role="presentation"
          onClick={() => setDrawerOpen(false)}
        />
      )}

      <aside className={`sidebar ${drawerOpen ? "sidebar-open" : ""}`} aria-label="Primary navigation">
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <button type="button" className="sidebar-brand" onClick={onGoHome}>
            <BrandMark />
            <span>OpenCall</span>
          </button>
          {drawerOpen && (
            <button
              type="button"
              className="btn btn-ghost btn-icon"
              aria-label="Close navigation menu"
              onClick={() => setDrawerOpen(false)}
              style={{ marginBottom: 8 }}
            >
              <NavIcon name="close" />
            </button>
          )}
        </div>

        <nav className="sidebar-nav">
          {NAV_GROUPS.map((group) => (
            <div className="nav-group" key={group.label}>
              <div className="nav-group-label">{group.label}</div>
              {group.items.map((item) => {
                const isActive = page === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className="nav-item"
                    aria-current={isActive ? "page" : undefined}
                    onClick={() => selectPage(item.id)}
                  >
                    <NavIcon name={item.id} />
                    <span className="nav-item-label">{item.label}</span>
                    {item.id === "live-call" && call.running && (
                      <span className="nav-dot nav-dot-live" aria-label="Call active" />
                    )}
                    {item.id === "messages" && (state?.message_count || 0) > 0 && (
                      <span className="nav-count">{state?.message_count}</span>
                    )}
                    {item.id === "setup" && state && !state.setup_ready && (
                      <span className="nav-dot nav-dot-warn" aria-label="Setup incomplete" />
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <button
            type="button"
            className="nav-item"
            onClick={() => onThemeChange(theme === "dark" ? "light" : "dark")}
          >
            <NavIcon name="sun" />
            <span className="nav-item-label">
              {theme === "dark" ? "Light mode" : "Dark mode"}
            </span>
          </button>
          <button type="button" className="nav-item" onClick={onGoHome}>
            <NavIcon name="home" />
            <span className="nav-item-label">Landing page</span>
          </button>
        </div>
      </aside>

      <main className="app-content">
        {offline && (
          <div className="page-wrap" style={{ marginBottom: 14 }}>
            <ErrorBanner message="Cannot reach the local OpenCall server. Check that ./scripts/run.sh is running." />
          </div>
        )}

        {page === "new-call" && (
          <CallView
            call={call}
            disclosure={state?.disclosure || "Hello! I am an AI assistant, and this call is transcribed."}
            instructions={state?.default_instructions || "You are a helpful, friendly voice assistant."}
            setupReady={state?.setup_ready ?? true}
            missingCount={state?.missing_count ?? 0}
            onStarted={() => selectPage("live-call")}
            onOpenInstructions={() => selectPage("instructions")}
            onOpenSetup={() => selectPage("setup")}
          />
        )}
        {page === "live-call" && <LiveView call={call} />}
        {page === "history" && <HistoryView />}
        {page === "instructions" && (
          <InstructionsView
            onSaved={(text) =>
              setState((prev) => (prev ? { ...prev, default_instructions: text } : prev))
            }
          />
        )}
        {page === "tools" && <ToolsView />}
        {page === "schedule" && <ScheduleView />}
        {page === "messages" && <MessagesView />}
        {page === "setup" && (
          <SetupView
            onRefreshParent={() => void refreshState()}
            onDone={() => selectPage("new-call")}
          />
        )}
        {page === "settings" && (
          <SettingsView
            theme={theme}
            onThemeChange={onThemeChange}
            onRefreshParent={() => void refreshState()}
          />
        )}
      </main>
    </div>
  );
}
