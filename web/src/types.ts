export type CallPhase = "idle" | "loading" | "ringing" | "connected" | "ending";

export type ActiveNode =
  | "idle"
  | "caller"
  | "audio_in"
  | "transcribing"
  | "thinking"
  | "tool_call"
  | "synthesizing"
  | "audio_out"
  | "tts";

export type ThemeMode = "light" | "dark" | "system";

export type PageId =
  | "new-call"
  | "live-call"
  | "history"
  | "instructions"
  | "tools"
  | "schedule"
  | "messages"
  | "setup"
  | "settings";

export interface TranscriptEntry {
  time: string;
  role: "ai" | "caller" | "tool" | "system";
  text: string;
}

export interface CallSnapshot {
  running: boolean;
  phase: CallPhase;
  active_node: ActiveNode;
  target: string;
  elapsed_seconds: number;
  last_error: string;
  logs: string[];
  transcript: TranscriptEntry[];
}

export interface AppState {
  call: CallSnapshot;
  disclosure: string;
  message_count: number;
  setup_ready: boolean;
  missing_count: number;
  voice: string;
  default_greeting?: string;
  default_instructions: string;
}

export interface SetupCheckItem {
  id: string;
  label: string;
  ok: boolean;
  detail: string;
  hint: string;
  source?: string;
  docs_url?: string;
  install_command?: string;
}

export interface SetupResponse {
  ready: boolean;
  checks: SetupCheckItem[];
}

export interface SecretInfo {
  saved: boolean;
  last4: string;
  source: "env" | "file" | "none";
  env_name: string;
  read_only: boolean;
}

export interface SettingValueInfo<T = string | number> {
  value: T;
  source: "env" | "file" | "default";
  env_name: string;
  read_only: boolean;
}

export interface SettingsResponse {
  ok?: boolean;
  message?: string;
  secrets: {
    tg_api_id: SecretInfo;
    tg_api_hash: SecretInfo;
    groq_api_key: SecretInfo;
  };
  settings: {
    voice: SettingValueInfo<string>;
    stt_lang: SettingValueInfo<string>;
    vad_threshold: SettingValueInfo<number>;
    pause_seconds: SettingValueInfo<number>;
    turn_seconds: SettingValueInfo<number>;
    system_instructions: SettingValueInfo<string>;
    default_greeting: SettingValueInfo<string>;
  };
}

export interface TelegramStatus {
  logged_in: boolean;
  pending_code: boolean;
  needs_password: boolean;
}

export interface ModelDownloadStatus {
  state: "idle" | "downloading" | "completed" | "error";
  current_file: string;
  downloaded_bytes: number;
  total_bytes: number;
  percent: number;
  error: string;
  files: { name: string; present: boolean }[];
}

export interface CallRecord {
  id: string;
  target: string;
  started_at: number;
  ended_at: number | null;
  duration_seconds: number;
  status: string;
  transcript: TranscriptEntry[];
}

export interface InboxMessage {
  timestamp: string;
  text: string;
}

export interface CustomTool {
  name: string;
  description: string;
  kind: "answer" | "collect" | "page" | "api";
}

export interface PythonTool {
  name: string;
  description: string;
}

export interface ToolsResponse {
  built_in: string[];
  off: string[];
  custom: CustomTool[];
  python: PythonTool[];
}
