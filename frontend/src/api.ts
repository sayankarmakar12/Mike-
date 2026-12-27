/* Copyright (c) 2026 Sayan. All Rights Reserved. */

export type HealthInfo = {
  ok: boolean;
  mode: 'local' | 'cloud' | 'hybrid' | 'none';
  provider: string;
  cloud_model: string | null;
  cloud_ready: boolean;
  local_model: string | null;
  ollama_ok: boolean;
  ollama_models: string[];
  last: { mode: string; model: string; provider: string; latency_ms: number };
  system: {
    cpu_percent: number;
    ram_percent: number;
    ram_used_gb: number;
    ram_total_gb: number;
    disk_percent: number;
    battery_percent: number | null;
    battery_plugged: boolean | null;
    platform: string;
    time: string;
  };
  pilot?: { active: boolean; status: string; last_command: string };
};

export type ToolSchema = {
  type: string;
  function: {
    name: string;
    description: string;
    parameters: {
      type: string;
      properties?: Record<string, { type: string; description?: string }>;
      required?: string[];
    };
  };
};

export type ActionLog = { id: number; ts: number; tool: string; args: string; result: string };
export type MemoryItem = { id: number; key: string; value: string; updated_at: number };
export type ReminderItem = { id: number; text: string; due_at: string; done: number; created_at?: number };
export type PilotControl = { type: string; name: string };

export type SettingsData = {
  values: Record<string, string>;
  keys_set: Record<string, boolean>;
  keys_masked: Record<string, string>;
  providers: string[];
  openrouter_free_models: string[];
  config_file: string;
};

export async function fetchHealth(): Promise<HealthInfo> {
  const r = await fetch('/api/health');
  if (!r.ok) throw new Error('Health check failed');
  return r.json();
}

export async function fetchSettings(): Promise<SettingsData> {
  const r = await fetch('/api/settings');
  if (!r.ok) throw new Error('Settings load failed');
  return r.json();
}

export async function saveSettings(updates: Record<string, string>): Promise<void> {
  const r = await fetch('/api/settings', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ updates }),
  });
  if (!r.ok) throw new Error('Settings save failed');
}

export async function fetchTools(): Promise<ToolSchema[]> {
  const r = await fetch('/api/tools');
  if (!r.ok) return [];
  const d = await r.json();
  return d.tools || [];
}

export async function executeTool(name: string, args: Record<string, unknown> = {}): Promise<string> {
  const r = await fetch(`/api/tools/${encodeURIComponent(name)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(args),
  });
  const d = await r.json();
  return d.result || '';
}

export async function fetchActions(limit = 30): Promise<ActionLog[]> {
  const r = await fetch(`/api/actions?limit=${limit}`);
  if (!r.ok) return [];
  const d = await r.json();
  return d.actions || [];
}

export async function fetchMemories(): Promise<MemoryItem[]> {
  const r = await fetch('/api/memories');
  if (!r.ok) return [];
  const d = await r.json();
  return d.memories || [];
}

export async function addMemory(key: string, value: string): Promise<string> {
  const r = await fetch('/api/memories', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ key, value }),
  });
  const d = await r.json();
  return d.result || '';
}

export async function deleteMemory(key: string): Promise<string> {
  const r = await fetch(`/api/memories/${encodeURIComponent(key)}`, { method: 'DELETE' });
  const d = await r.json();
  return d.result || '';
}

export async function fetchReminders(includeDone = false): Promise<ReminderItem[]> {
  const r = await fetch(`/api/reminders?include_done=${includeDone}`);
  if (!r.ok) return [];
  const d = await r.json();
  return d.reminders || [];
}

export async function addReminder(text: string, minutesFromNow: number): Promise<string> {
  const r = await fetch('/api/reminders', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, minutes_from_now: minutesFromNow }),
  });
  const d = await r.json();
  return d.result || '';
}

export async function completeReminder(id: number): Promise<string> {
  const r = await fetch(`/api/reminders/${id}/done`, { method: 'POST' });
  const d = await r.json();
  return d.result || '';
}

export async function fetchPilotControls(): Promise<PilotControl[]> {
  const r = await fetch('/api/pilot/controls');
  if (!r.ok) return [];
  const d = await r.json();
  return d.controls || [];
}

export async function runPilot(command: string): Promise<string> {
  const r = await fetch('/api/pilot/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ command }),
  });
  const d = await r.json();
  return d.result || 'Done.';
}

export async function sendChat(
  messages: Array<{ role: string; content: string }>,
  preferLocal: boolean,
): Promise<{ text: string; meta?: { model?: string; provider?: string; latency_ms?: number } }> {
  const r = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages, prefer_local: preferLocal }),
  });
  if (!r.ok) {
    const err = await r.json().catch(() => ({ detail: `HTTP ${r.status}` }));
    throw new Error(err.detail || `HTTP ${r.status}`);
  }
  return r.json();
}

export async function askScreen(question: string): Promise<string> {
  const r = await fetch('/api/screen', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  });
  const d = await r.json();
  return d.text || 'Unable to inspect screen.';
}

export async function speakText(text: string): Promise<Blob> {
  const r = await fetch('/api/speak', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });
  if (!r.ok) throw new Error('Speech synthesis failed');
  return r.blob();
}
