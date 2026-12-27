/* Copyright (c) 2026 Sayan. All Rights Reserved. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { Crosshair, Eye, Mic, MicOff, Send, Settings2, Volume2, VolumeX, X } from 'lucide-react';
import {
  askScreen,
  fetchActions,
  fetchHealth,
  fetchMemories,
  fetchReminders,
  fetchSettings,
  runPilot,
  saveSettings,
  sendChat,
  speakText,
  type ActionLog,
  type HealthInfo,
  type MemoryItem,
  type ReminderItem,
  type SettingsData,
} from './api';
import { NeuralOrb, type OrbMode } from './components/NeuralOrb';

type ChatLine = { role: 'user' | 'assistant'; text: string; meta?: string };

const ACCENTS = [
  { id: 'red', label: 'Mike Red', hex: '#ff2a1f' },
  { id: 'blue', label: 'Neon Blue', hex: '#2f9bff' },
  { id: 'cyan', label: 'Arc Cyan', hex: '#3ee6ff' },
  { id: 'crimson', label: 'Crimson', hex: '#ff4d5e' },
  { id: 'gold', label: 'Gold', hex: '#ffc247' },
  { id: 'emerald', label: 'Emerald', hex: '#3dffa8' },
  { id: 'violet', label: 'Violet', hex: '#b388ff' },
];

export function App() {
  const [accent, setAccent] = useState('#ff2a1f');
  const [mode, setMode] = useState<OrbMode>('idle');
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [actions, setActions] = useState<ActionLog[]>([]);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [reminders, setReminders] = useState<ReminderItem[]>([]);
  const [messages, setMessages] = useState<ChatLine[]>([
    { role: 'assistant', text: 'Mike is online, sir. Ask me anything, or press the mic to speak.' },
  ]);
  const [draft, setDraft] = useState('');
  const [speakOn, setSpeakOn] = useState(true);
  const [preferLocal, setPreferLocal] = useState(false);
  const [listening, setListening] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [settingsData, setSettingsData] = useState<SettingsData | null>(null);
  const [form, setForm] = useState<Record<string, string>>({});
  const [savedNotice, setSavedNotice] = useState('');
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const recogRef = useRef<any>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const refreshSideData = useCallback(async () => {
    try {
      const [h, a, m, r] = await Promise.all([
        fetchHealth(),
        fetchActions(),
        fetchMemories(),
        fetchReminders(),
      ]);
      setHealth(h);
      setActions(a);
      setMemories(m);
      setReminders(r);
    } catch {
      /* backend restarting */
    }
  }, []);

  useEffect(() => {
    document.documentElement.style.setProperty('--acc', accent);
  }, [accent]);

  useEffect(() => {
    void refreshSideData();
    const id = window.setInterval(refreshSideData, 8000);
    return () => window.clearInterval(id);
  }, [refreshSideData]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const playVoice = useCallback(
    async (text: string) => {
      if (!speakOn || !text.trim()) {
        setMode('idle');
        return;
      }
      try {
        setMode('speaking');
        const blob = await speakText(text);
        const url = URL.createObjectURL(blob);
        const audio = audioRef.current || new Audio();
        audioRef.current = audio;
        audio.src = url;
        audio.onended = () => {
          URL.revokeObjectURL(url);
          setMode('idle');
        };
        await audio.play();
      } catch {
        setMode('idle');
      }
    },
    [speakOn],
  );

  const handleSend = useCallback(
    async (raw?: string) => {
      const text = (raw ?? draft).trim();
      if (!text) return;
      setDraft('');
      const next: ChatLine[] = [...messages, { role: 'user', text }];
      setMessages(next);
      setMode('thinking');
      try {
        if (/^pilot\b/i.test(text)) {
          const cmd = text.replace(/^pilot\s*[:,-]?\s*/i, '');
          const result = await runPilot(cmd);
          setMessages([...next, { role: 'assistant', text: result, meta: 'Pilot' }]);
          await playVoice(result);
          void refreshSideData();
          return;
        }
        const resp = await sendChat(
          next.map((m) => ({ role: m.role, content: m.text })),
          preferLocal,
        );
        const meta = resp.meta?.model ? `${resp.meta.provider} · ${resp.meta.model}` : undefined;
        setMessages([...next, { role: 'assistant', text: resp.text, meta }]);
        await playVoice(resp.text);
        void refreshSideData();
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        setMode('error');
        setMessages([...next, { role: 'assistant', text: `Error: ${msg}` }]);
        window.setTimeout(() => setMode('idle'), 2000);
      }
    },
    [draft, messages, playVoice, preferLocal, refreshSideData],
  );

  const toggleMic = () => {
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setMessages((m) => [...m, { role: 'assistant', text: 'Voice recognition is not supported in this browser. Please type instead.' }]);
      return;
    }
    if (listening && recogRef.current) {
      recogRef.current.stop();
      setListening(false);
      setMode('idle');
      return;
    }
    const rec = new SpeechRec();
    rec.lang = 'en-US';
    rec.interimResults = false;
    rec.onstart = () => {
      setListening(true);
      setMode('listening');
    };
    rec.onresult = (e: any) => {
      const heard = e.results?.[0]?.[0]?.transcript || '';
      if (heard) void handleSend(heard);
    };
    rec.onerror = () => {
      setListening(false);
      setMode('idle');
    };
    rec.onend = () => {
      setListening(false);
    };
    recogRef.current = rec;
    rec.start();
  };

  const handleScreenLook = async () => {
    setMode('thinking');
    try {
      const text = await askScreen('Briefly tell me what is visible on my screen.');
      setMessages((m) => [...m, { role: 'assistant', text, meta: 'Local Vision' }]);
      await playVoice(text);
    } catch {
      setMode('idle');
    }
  };

  const openSettings = async () => {
    setShowSettings(true);
    setSavedNotice('');
    try {
      const data = await fetchSettings();
      setSettingsData(data);
      setForm({ ...data.values });
    } catch {
      /* ignore */
    }
  };

  const handleSaveSettings = async () => {
    try {
      await saveSettings(form);
      setSavedNotice('Saved! Active provider updated.');
      void refreshSideData();
      const fresh = await fetchSettings();
      setSettingsData(fresh);
      setForm({ ...fresh.values });
    } catch (e) {
      setSavedNotice(`Failed: ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  return (
    <div className="mike-shell">
      <div className="mike-grid-bg" />

      <header className="mike-top">
        <div>
          <div className="mike-brand">M·I·K·E</div>
          <div className="mike-sub">Personal AI Assistant · Copyright (c) 2026 Sayan</div>
          <div className="mike-badges">
            <span className={`badge ${health?.ok ? 'ok' : 'warn'}`}>
              Mode: {health ? health.mode.toUpperCase() : 'CONNECTING'}
            </span>
            <span className={`badge ${health?.ollama_ok ? 'ok' : 'warn'}`}>
              Ollama: {health?.local_model || 'offline'}
            </span>
            <span className={`badge ${health?.cloud_ready ? 'ok' : 'warn'}`}>
              OpenRouter: {health?.cloud_ready ? 'ready' : 'add key in Settings'}
            </span>
          </div>
        </div>
        <div className="top-actions">
          <button
            className={`icon-btn ${preferLocal ? 'active' : ''}`}
            onClick={() => setPreferLocal((v) => !v)}
            title="Toggle Local Ollama Only"
          >
            {preferLocal ? 'Local Only' : 'Auto Hybrid'}
          </button>
          <button className="icon-btn" onClick={handleScreenLook} title="Read screen locally">
            <Eye size={15} /> Screen
          </button>
          <button className="icon-btn" onClick={() => setSpeakOn((v) => !v)} title="Toggle voice reply">
            {speakOn ? <Volume2 size={15} /> : <VolumeX size={15} />}
          </button>
          <button className="icon-btn" onClick={openSettings}>
            <Settings2 size={15} /> Settings
          </button>
        </div>
      </header>

      <main className="mike-main">
        <section className="panel">
          <h2 className="panel-title">Conversation</h2>
          <div className="transcript">
            {messages.map((m, i) => (
              <div key={i} className={`msg ${m.role === 'user' ? 'user' : 'mike'}`}>
                <b>{m.role === 'user' ? 'You' : 'Mike'}</b>
                {m.text}
                {m.meta && <small style={{ display: 'block', color: 'var(--muted)', marginTop: 4, fontSize: 10 }}>{m.meta}</small>}
              </div>
            ))}
            <div ref={bottomRef} />
          </div>
        </section>

        <section className="orb-stage">
          <button className="orb-button" onClick={toggleMic} aria-label="Toggle microphone">
            <NeuralOrb mode={mode} color={accent} />
          </button>
          <div className="orb-status">{mode === 'idle' ? 'Ready · click orb or type' : mode}</div>
        </section>

        <section className="panel">
          <h2 className="panel-title">System</h2>
          <div className="stats-grid">
            <div className="stat-card">
              <span>CPU</span>
              <strong>{health ? `${health.system.cpu_percent}%` : '—'}</strong>
            </div>
            <div className="stat-card">
              <span>RAM</span>
              <strong>{health ? `${health.system.ram_percent}%` : '—'}</strong>
            </div>
            <div className="stat-card">
              <span>Disk</span>
              <strong>{health ? `${health.system.disk_percent}%` : '—'}</strong>
            </div>
            <div className="stat-card">
              <span>Latency</span>
              <strong>{health?.last?.latency_ms ? `${health.last.latency_ms}ms` : '—'}</strong>
            </div>
          </div>

          <h2 className="panel-title">Memories ({memories.length})</h2>
          <div className="list-scroll" style={{ maxHeight: 110, marginBottom: 10 }}>
            {memories.length === 0 && <div className="mini-item">No saved memories yet.</div>}
            {memories.map((m) => (
              <div key={m.id} className="mini-item">
                <b>{m.key}</b>: {m.value}
              </div>
            ))}
          </div>

          <h2 className="panel-title">Reminders ({reminders.length})</h2>
          <div className="list-scroll" style={{ maxHeight: 100, marginBottom: 10 }}>
            {reminders.length === 0 && <div className="mini-item">No active reminders.</div>}
            {reminders.map((r) => (
              <div key={r.id} className="mini-item">
                {r.text}
                <small>{r.due_at}</small>
              </div>
            ))}
          </div>

          <h2 className="panel-title">Recent Tools</h2>
          <div className="list-scroll">
            {actions.length === 0 && <div className="mini-item">No tool calls yet.</div>}
            {actions.map((a) => (
              <div key={a.id} className="mini-item">
                <b>{a.tool}</b>
                <small>{a.result.slice(0, 70)}</small>
              </div>
            ))}
          </div>
        </section>
      </main>

      <form
        className="mike-bar"
        onSubmit={(e) => {
          e.preventDefault();
          void handleSend();
        }}
      >
        <button type="button" className="send-btn" onClick={toggleMic} title="Voice input">
          {listening ? <MicOff size={16} /> : <Mic size={16} />}
        </button>
        <button
          type="button"
          className="send-btn"
          onClick={() => setDraft((d) => (d ? d : 'pilot open calculator'))}
          title="Pilot command shortcut"
        >
          <Crosshair size={16} />
        </button>
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Ask Mike anything, or type 'pilot open notepad'..."
        />
        <button type="submit" className="send-btn" aria-label="Send">
          <Send size={16} />
        </button>
      </form>

      {showSettings && (
        <div className="drawer-scrim" onClick={() => setShowSettings(false)}>
          <aside className="drawer" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h2 style={{ margin: 0, fontSize: 16 }}>Mike Settings</h2>
              <button className="icon-btn" onClick={() => setShowSettings(false)}>
                <X size={15} />
              </button>
            </div>

            <div className="field">
              <span>Accent Color</span>
              <div className="swatches">
                {ACCENTS.map((a) => (
                  <button
                    key={a.id}
                    className={`swatch ${accent === a.hex ? 'active' : ''}`}
                    style={{ background: a.hex }}
                    title={a.label}
                    onClick={() => setAccent(a.hex)}
                  />
                ))}
              </div>
            </div>

            <label className="field">
              Provider
              <select
                value={form.MIKE_PROVIDER || 'openrouter'}
                onChange={(e) => setForm((f) => ({ ...f, MIKE_PROVIDER: e.target.value }))}
              >
                {(settingsData?.providers || ['openrouter', 'ollama']).map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </label>

            <label className="field">
              OpenRouter API Key ({settingsData?.keys_masked?.OPENROUTER_API_KEY || 'not set'})
              <input
                type="password"
                placeholder="sk-or-v1-..."
                value={form.OPENROUTER_API_KEY || ''}
                onChange={(e) => setForm((f) => ({ ...f, OPENROUTER_API_KEY: e.target.value }))}
              />
            </label>

            <label className="field">
              Cloud Model (OpenRouter free failover enabled)
              <input
                value={form.MIKE_MODEL || ''}
                onChange={(e) => setForm((f) => ({ ...f, MIKE_MODEL: e.target.value }))}
              />
            </label>

            <label className="field">
              Local Ollama Model
              <input
                value={form.MIKE_LOCAL_MODEL || ''}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    MIKE_LOCAL_MODEL: e.target.value,
                    MIKE_VISION_MODEL: e.target.value,
                  }))
                }
              />
            </label>

            <label className="field">
              Your City (for weather)
              <input
                value={form.MIKE_HOME_CITY || ''}
                onChange={(e) => setForm((f) => ({ ...f, MIKE_HOME_CITY: e.target.value }))}
              />
            </label>

            <label className="field">
              Creator Name
              <input
                value={form.MIKE_CREATOR || 'Sayan'}
                onChange={(e) => setForm((f) => ({ ...f, MIKE_CREATOR: e.target.value }))}
              />
            </label>

            <button className="primary-btn" onClick={handleSaveSettings}>
              Save Settings
            </button>
            {savedNotice && <div style={{ fontSize: 12, color: '#7cffc3' }}>{savedNotice}</div>}
            <div style={{ marginTop: 'auto', fontSize: 11, color: 'var(--muted)', textAlign: 'center' }}>
              Mike v1.0.0 · Copyright (c) 2026 Sayan. All Rights Reserved.
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
