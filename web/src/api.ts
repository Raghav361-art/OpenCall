import type {
  AppState,
  CallRecord,
  InboxMessage,
  ModelDownloadStatus,
  SettingsResponse,
  SetupResponse,
  TelegramStatus,
  ToolsResponse,
} from "./types";

const UI_HEADERS = {
  "Content-Type": "application/json",
  "X-OpenCall-UI": "1",
};

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  const data = (await res.json()) as T & { error?: string; message?: string };
  if (!res.ok) {
    throw new Error(data.error || data.message || `Request failed (${res.status})`);
  }
  return data;
}

export const api = {
  getState: () => requestJson<AppState>("/api/state"),
  getSetup: () => requestJson<SetupResponse>("/api/setup"),
  getSettings: () => requestJson<SettingsResponse>("/api/settings"),
  updateSettings: (payload: Record<string, string | number>) =>
    requestJson<SettingsResponse>("/api/settings", {
      method: "POST",
      headers: UI_HEADERS,
      body: JSON.stringify(payload),
    }),
  deleteSecret: (key: string) =>
    requestJson<SettingsResponse>(`/api/settings/secrets/${encodeURIComponent(key)}`, {
      method: "DELETE",
      headers: { "X-OpenCall-UI": "1" },
    }),
  testGroq: (apiKey?: string) =>
    requestJson<{ ok: boolean; message: string }>("/api/setup/test-groq", {
      method: "POST",
      headers: UI_HEADERS,
      body: JSON.stringify(apiKey ? { api_key: apiKey } : {}),
    }),
  getTelegramStatus: () => requestJson<TelegramStatus>("/api/telegram/status"),
  telegramSendCode: (phone: string) =>
    requestJson<{ ok: boolean; message?: string; error?: string }>("/api/telegram/send-code", {
      method: "POST",
      headers: UI_HEADERS,
      body: JSON.stringify({ phone }),
    }),
  telegramVerify: (code: string, password = "") =>
    requestJson<{ ok: boolean; logged_in?: boolean; needs_password?: boolean; message?: string; error?: string }>(
      "/api/telegram/verify",
      {
        method: "POST",
        headers: UI_HEADERS,
        body: JSON.stringify({ code, password }),
      },
    ),
  telegramLogout: () =>
    requestJson<{ ok: boolean; logged_in: boolean; message: string }>("/api/telegram/logout", {
      method: "POST",
      headers: UI_HEADERS,
    }),
  getModelsStatus: () => requestJson<ModelDownloadStatus>("/api/models/status"),
  downloadModels: () =>
    requestJson<ModelDownloadStatus>("/api/models/download", {
      method: "POST",
      headers: UI_HEADERS,
    }),
  getHistory: () => requestJson<{ calls: CallRecord[] }>("/api/history"),
  getMessages: () => requestJson<{ messages: InboxMessage[] }>("/api/messages"),
  getSchedule: () => requestJson<{ text: string }>("/api/schedule"),
  saveSchedule: (text: string) =>
    requestJson<{ ok: boolean; text: string }>("/api/schedule", {
      method: "POST",
      headers: UI_HEADERS,
      body: JSON.stringify({ text }),
    }),
  getInstructions: () =>
    requestJson<{ text: string; default_text: string }>("/api/instructions"),
  saveInstructions: (text: string) =>
    requestJson<{ ok: boolean; text: string }>("/api/instructions", {
      method: "POST",
      headers: UI_HEADERS,
      body: JSON.stringify({ text }),
    }),
  getTools: () => requestJson<ToolsResponse>("/api/tools"),
  addTool: (payload: Record<string, string>) =>
    requestJson<{ ok: boolean; tools: ToolsResponse }>("/api/tools", {
      method: "POST",
      headers: UI_HEADERS,
      body: JSON.stringify(payload),
    }),
  deleteOrToggleTool: (name: string) =>
    requestJson<{ ok: boolean; tools: ToolsResponse }>(
      `/api/tools/${encodeURIComponent(name)}`,
      {
        method: "DELETE",
        headers: { "X-OpenCall-UI": "1" },
      },
    ),
  startCall: (payload: { target: string; greeting: string }) =>
    requestJson<{ ok: boolean; error?: string }>("/api/calls/start", {
      method: "POST",
      headers: UI_HEADERS,
      body: JSON.stringify(payload),
    }),
  say: (text: string) =>
    requestJson<{ ok: boolean }>("/api/calls/say", {
      method: "POST",
      headers: UI_HEADERS,
      body: JSON.stringify({ text }),
    }),
  hangup: () =>
    requestJson<{ ok: boolean }>("/api/calls/hangup", {
      method: "POST",
      headers: UI_HEADERS,
    }),
};

export function formatDuration(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const mins = Math.floor(s / 60);
  const secs = s % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}
